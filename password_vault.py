"""Explicit user-exported Chrome password CSV -> authenticated encrypted archive.

Never accesses browser credential databases, OS credential stores, cookies, or browser
processes. Only a manually selected CSV is read. No secret is logged or stored in settings.
"""
import os,csv,io,secrets,hashlib,uuid
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from network_share import drive_kind

MAGIC=b'RSPW1\x00'
SALT_SIZE=16
NONCE_SIZE=12
ITERATIONS=600_000
MAX_BYTES=20*1024*1024

def local_path(path):
    p=Path(path)
    if not p.is_absolute() or drive_kind(p)!='local':raise ValueError('敏感資料僅允許使用本機固定磁碟，不可使用共用碟或外接裝置')
    return p

def validate_passphrase(passphrase):
    if not isinstance(passphrase,str) or not 16<=len(passphrase)<=512:
        raise ValueError('請使用至少 16 字元的獨立備份密語（不必等於 Chrome 密碼）')
    return passphrase.encode('utf-8')

def derive(passphrase,salt):
    return hashlib.pbkdf2_hmac('sha256',validate_passphrase(passphrase),salt,ITERATIONS,32)

def password_header(data):
    try:
        header=next(csv.reader(io.StringIO(data.decode('utf-8-sig',errors='strict'))))
        return {'url','username','password'}.issubset({x.strip().lower() for x in header})
    except (UnicodeError,StopIteration,csv.Error):return False

def is_plain_password_export(path):
    """Only inspect a CSV header; don't search for or extract any credentials."""
    p=Path(path)
    # Never transfer Chrome's encrypted login database or associated temp/journal files.
    if p.name.lower().startswith('login data') and any(x.lower()=='chrome' for x in p.parts) and any(x.lower()=='user data' for x in p.parts):return True
    if p.suffix.lower()!='.csv':return False
    if 'chrome passwords' in p.name.lower() or 'chrome 密碼' in p.name.lower():return True
    try:
        with p.open('rb') as f:line=f.readline(4096)
        return password_header(line)
    except OSError:
        return False

def is_vault_file(path):
    p=Path(path)
    if p.suffix.lower()!='.rspw':return False
    try:
        with p.open('rb') as f:return f.read(len(MAGIC))==MAGIC
    except OSError:return False

def encrypt_export(source,passphrase,vault_dir):
    p=local_path(source)
    if not p.is_file() or p.is_symlink() or p.suffix.lower()!='.csv':raise ValueError('請手動選取 Chrome 官方匯出的本機 CSV')
    if p.stat().st_size>MAX_BYTES:raise ValueError('密碼匯出檔上限 20 MiB，請分次匯出')
    with p.open('rb') as f:data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES or not password_header(data.splitlines(keepends=True)[0] if data else b''):
        raise ValueError('檔案不是有效的 Chrome 密碼 CSV（需有 url、username、password 欄）')
    salt=secrets.token_bytes(SALT_SIZE);nonce=secrets.token_bytes(NONCE_SIZE)
    header=MAGIC+salt+nonce
    ciphertext=AESGCM(derive(passphrase,salt)).encrypt(nonce,data,header)
    # Encrypted archive only; no plaintext intermediate file is generated.
    directory=local_path(vault_dir);directory.mkdir(parents=True,exist_ok=True)
    target=directory/('chrome-passwords-'+uuid.uuid4().hex[:12]+'.rspw')
    partial=target.with_suffix('.partial')
    try:
        with partial.open('xb') as f:f.write(header+ciphertext);f.flush();os.fsync(f.fileno())
        os.replace(partial,target)
    finally:partial.unlink(missing_ok=True)
    return target

def decrypt_export(vault,passphrase,private_dir):
    p=local_path(vault)
    if not is_vault_file(p) or p.stat().st_size>MAX_BYTES+128:raise ValueError('不是有效的 RelaySafe 加密密碼備份')
    with p.open('rb') as f:data=f.read(MAX_BYTES+129)
    n=len(MAGIC);header=data[:n+SALT_SIZE+NONCE_SIZE]
    salt=data[n:n+SALT_SIZE];nonce=data[n+SALT_SIZE:n+SALT_SIZE+NONCE_SIZE]
    if len(nonce)!=NONCE_SIZE:raise ValueError('加密封包不完整')
    try:plain=AESGCM(derive(passphrase,salt)).decrypt(nonce,data[len(header):],header)
    except InvalidTag:raise ValueError('密語錯誤或加密封包遭修改；未產生 CSV') from None
    if not password_header(plain.splitlines(keepends=True)[0] if plain else b''):raise ValueError('解密內容不是有效密碼匯出檔')
    d=local_path(private_dir);d.mkdir(parents=True,exist_ok=True)
    target=d/('chrome-passwords-import-'+uuid.uuid4().hex[:12]+'.csv')
    # Never overwrite existing CSV. User is responsible for deleting it after import.
    created=False
    try:
        with target.open('xb') as f:
            created=True;f.write(plain);f.flush();os.fsync(f.fileno())
    except BaseException:
        if created:target.unlink(missing_ok=True)
        raise
    return target
