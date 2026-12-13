"""Windows drive classification and explicit relay location policy."""
import os, ntpath, ctypes
from pathlib import Path

def drive_kind(path,windows=None,drive_type=None):
    windows=os.name=='nt' if windows is None else windows
    if not windows:return 'local'
    value=str(path).replace('/','\\')
    if value.startswith('\\\\?\\UNC\\'):value='\\\\'+value[8:]
    if value.startswith(('\\\\?\\','\\\\.\\')):return 'unknown'
    drive,_=ntpath.splitdrive(value)
    if drive.startswith('\\\\') and len(drive.strip('\\').split('\\'))>=2:return 'network'
    if not drive or not ntpath.isabs(value):return 'unknown'
    try:
        fn=drive_type or ctypes.windll.kernel32.GetDriveTypeW
        if drive_type is None:
            fn.argtypes=[ctypes.c_wchar_p];fn.restype=ctypes.c_uint
        return {2:'removable',3:'local',4:'network',5:'optical',6:'ram'}.get(fn(drive+'\\'),'unknown')
    except (AttributeError,OSError):return 'unknown'

def validate_share(path,network_only=True,require_exists=False):
    if not path or not Path(path).is_absolute():raise ValueError('共用碟必須使用完整路徑（網路磁碟代號或 UNC）')
    p=Path(path);kind=drive_kind(p)
    if kind in ('removable','optical'):raise ValueError('不支援外接／卸除式儲存裝置作為中轉站')
    if os.name=='nt' and network_only and kind!='network':
        raise ValueError('公司模式只允許網路磁碟；請確認映射磁碟已連線，或輸入 UNC 路徑')
    if require_exists and not p.is_dir():raise OSError('共用碟未連線或資料夾不存在；請確認公司網路及 Windows 存取權限後重試')
    return kind

def ensure_share(settings):
    return validate_share(settings.get('share'),settings.get('network_only',os.name=='nt'),True)
