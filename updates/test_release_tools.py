"""Offline release-tool tests; no credentials, actual drafts, tags or releases are created."""
import copy,sys
from pathlib import Path
import pytest
import prepare_release,publish_draft
from release_tools import CERTIFICATE_SHA256,GitHubError,parse_apk_info,parse_tag,repository_name

@pytest.mark.parametrize('tag',['2.0.3','v2.0.3','v2.0.3+0','v2.0.3+2147483648','v2.0.3+41;echo x','../v2.0.3+41'])
def test_invalid_tags(tag):
    with pytest.raises(ValueError):parse_tag(tag)

@pytest.mark.parametrize('repo',['https://github.com/a/b','../a','a/b/c','a/..','a/b?token=x'])
def test_invalid_repository(repo):
    with pytest.raises(ValueError):repository_name(repo)

def test_apk_certificate_and_package_validation():
    badging="package: name='com.siracepte.sira_cepte' versionCode='41' versionName='2.0.3'\nsdkVersion:'26'"
    signing='Signer #1 certificate SHA-256 digest: '+CERTIFICATE_SHA256
    assert parse_apk_info(badging,signing)['versionCode']==41
    with pytest.raises(ValueError):parse_apk_info(badging,signing.replace(CERTIFICATE_SHA256,'0'*64))
    with pytest.raises(ValueError):parse_apk_info(badging.replace('com.siracepte.sira_cepte','wrong.app'),signing)

def test_current_apk_cannot_be_prepared_as_new_release(monkeypatch,tmp_path):
    output=tmp_path/'must-not-exist'
    monkeypatch.setattr(sys,'argv',['prepare_release.py','--apk','test.apk','--sdk','sdk','--signing-properties','unused','--notes-file','unused','--output',str(output)])
    monkeypatch.setattr(prepare_release,'inspect_apk',lambda *args:{'versionCode':40})
    with pytest.raises(ValueError):prepare_release.main()
    assert not output.exists()

def test_publish_requires_exact_confirmation(monkeypatch):
    monkeypatch.setattr(sys,'argv',['publish_draft.py','--repository','owner/repo','--tag','v2.0.3+41','--confirm','yes','--sdk','sdk'])
    monkeypatch.setattr(publish_draft,'GitHub',lambda *args:pytest.fail('GitHub accessed before confirmation validation'))
    with pytest.raises(ValueError):publish_draft.main()

@pytest.mark.parametrize('condition',['approved','missing_asset','changed_asset','latest_advanced'])
def test_publish_transaction_guards(monkeypatch,condition):
    assets=[{'name':name,'id':i+1,'size':3,'digest':'test','updated_at':'test','state':'uploaded'} for i,name in enumerate(['SiraCepte.apk','release.json','SHA256SUMS.txt'])]
    release={'id':1,'tag_name':'v2.0.3+41','draft':True,'prerelease':False,'assets':assets}
    if condition=='missing_asset':assets.pop()
    published=[]
    class FakeGitHub:
        def __init__(self,*args):self.lookups=0;self.latest=0
        def draft_for_tag(self,tag):
            self.lookups+=1;value=copy.deepcopy(release)
            if condition=='changed_asset' and self.lookups>1:value['assets'][0]['id']=99
            return value
        def json(self,method,path,data=None):
            if method=='PATCH':published.append(data);return {'draft':False,'html_url':'https://github.com/owner/repo/releases/test'}
            self.latest+=1
            if condition=='latest_advanced' and self.latest>1:return {'tag_name':'v2.0.4+42'}
            raise GitHubError(404)
    def download(api,asset,destination,limit):Path(destination).write_bytes(b'apk')
    def verify(folder,*args,**kwargs):assert len(list(Path(folder).iterdir()))==3
    monkeypatch.setattr(sys,'argv',['publish_draft.py','--repository','owner/repo','--tag','v2.0.3+41','--confirm','PUBLISH v2.0.3+41','--sdk','sdk'])
    monkeypatch.setattr(publish_draft,'GitHub',FakeGitHub);monkeypatch.setattr(publish_draft,'download_asset',download);monkeypatch.setattr(publish_draft,'verify_artifacts',verify)
    if condition=='approved':publish_draft.main();assert published==[{'draft':False,'prerelease':False,'make_latest':'true'}]
    else:
        with pytest.raises(ValueError):publish_draft.main()
        assert not published
