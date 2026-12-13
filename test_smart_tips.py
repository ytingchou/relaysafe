import unittest
from smart_tips import contextual_tips,GUIDE_REVISION
class TipsTests(unittest.TestCase):
    def setUp(self):
        self.settings={'role':'sender','share':'Z:\\Share','network_only':True,'plans':[]}
        self.stats={'free':2_000_000_000,'packages':[],'restored':0}
    def ids(self,tips,page):return {x['id'] for x in tips[page]}
    def test_new_and_upgrade(self):
        tips=contextual_tips(self.settings,self.stats)
        self.assertTrue({'guide_update','smart_setup','password_sender','profile'}<=self.ids(tips,'home'))
        self.settings.update(onboarding_completed=True,onboarding_revision=GUIDE_REVISION)
        self.assertNotIn('guide_update',self.ids(contextual_tips(self.settings,self.stats),'home'))
    def test_sender_bottlenecks(self):
        self.settings.update(network_only=False,plans=[{'id':'p','name':'p','limit_mb':100}])
        self.stats['packages']=[{'plan':'p','size':45_000_000,'status':'ready','sha':'full','wire_sha':'thin','wire_size':35_000_000},{'plan':'p','size':5_000_000,'status':'sent'}]
        tips=contextual_tips(self.settings,self.stats,{'low':True,'critical':True},audit={'role':'sender','partial':True,'summary':{'not_backed_up':{'files':1}},'warnings':[]},uncovered={'uncovered':2},events=[{'message':'網路未連線'}])
        ids=self.ids(tips,'home')
        self.assertTrue({'network_mode','power','relay_retry','capacity','ready','waiting_ack','audit_incomplete','uncovered'}<=ids)
    def test_receiver_role(self):
        self.settings['role']='receiver'
        tips=contextual_tips(self.settings,self.stats)
        self.assertTrue({'mapping','receive','password_receiver'}<=self.ids(tips,'home'))
        self.assertNotIn('smart_setup',self.ids(tips,'home'));self.assertNotIn('profile',self.ids(tips,'home'))
        self.stats['restored']=3
        tips=contextual_tips(self.settings,self.stats,audit={'role':'receiver','summary':{'verified':{'files':3}},'warnings':[],'partial':False})
        self.assertTrue({'restore_check','audit_complete'}<=self.ids(tips,'home'))
        self.assertNotIn('mapping',self.ids(tips,'home'))
    def test_navigation_actions_only(self):
        tips=contextual_tips(self.settings,self.stats)
        actions={t['action'] for group in tips.values() for t in group}
        self.assertTrue(actions<={'guide','smart','profile','password','home','plans','relay','migration','activity','settings'})
if __name__=='__main__':unittest.main()
