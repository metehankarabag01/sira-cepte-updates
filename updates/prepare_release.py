"""Prepare a locally signed release, optionally upload an UNPUBLISHED draft. Never builds or bumps versions."""
import argparse,json,os,shutil,tempfile
from pathlib import Path
from urllib.parse import quote
from release_tools import HERE,BASELINE_CODE,GitHub,GitHubError,command,file_sha256,inspect_apk,verify_artifacts

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk',required=True);parser.add_argument('--sdk',required=True);parser.add_argument('--java',default='java')
    parser.add_argument('--signing-properties',required=True);parser.add_argument('--notes-file',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--upload-draft',action='store_true');parser.add_argument('--repository')
    args=parser.parse_args();info=inspect_apk(args.apk,args.sdk,args.java)
    if info['versionCode']<=BASELINE_CODE:raise ValueError('Current APK is already published. A future version requires the owner’s instruction.')
    notes=Path(args.notes_file).read_text(encoding='utf-8')
    if len(notes)>8000:raise ValueError('Release notes exceed 8000 characters.')
    folder=Path(args.output).resolve()
    if folder.exists():raise ValueError('Output must be a new directory; existing artifacts are never overwritten.')
    folder.mkdir(parents=True);shutil.copyfile(args.apk,folder/'SiraCepte.apk')
    data={'schema':1,**info,'tag':f"v{info['versionName']}+{info['versionCode']}",'notes':notes,'apk':{'name':'SiraCepte.apk','size':(folder/'SiraCepte.apk').stat().st_size,'sha256':file_sha256(folder/'SiraCepte.apk')}}
    with tempfile.TemporaryDirectory(prefix='sira-manifest-') as temporary:
        payload=Path(temporary)/'payload.json';payload.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
        command([args.java,HERE/'SignManifest.java',Path(args.signing_properties).resolve(),payload,folder/'release.json'])
    (folder/'SHA256SUMS.txt').write_text(data['apk']['sha256']+'  SiraCepte.apk\n'+file_sha256(folder/'release.json')+'  release.json\n',encoding='ascii')
    verify_artifacts(folder,args.sdk,args.java,expected_tag=data['tag'])
    print('Verified local artifacts: '+str(folder))
    if not args.upload_draft:return
    api=GitHub(args.repository,os.getenv('GH_TOKEN'))
    try:
        latest=api.json('GET','/releases/latest')
        from release_tools import parse_tag
        if info['versionCode']<=parse_tag(latest['tag_name'])[1]:raise ValueError('Release code is not newer than the latest published release.')
    except GitHubError as error:
        if error.status!=404:raise
    drafts=api.json('GET','/releases?per_page=100')
    if any(item.get('tag_name')==data['tag'] for item in drafts):raise ValueError('Tag already has a draft/release; refusing to overwrite.')
    release=api.json('POST','/releases',{'tag_name':data['tag'],'target_commitish':api.json('GET','')['default_branch'],'name':'Sıra Cepte '+info['versionName'],'body':notes,'draft':True,'prerelease':False})
    for name in ('SiraCepte.apk','release.json','SHA256SUMS.txt'):
        url='https://uploads.github.com/repos/'+api.repository+'/releases/'+str(release['id'])+'/assets?name='+quote(name)
        api.request('POST',url,(folder/name).read_bytes(),'application/octet-stream')
    print('Unpublished draft prepared: '+data['tag']+' (no release published).')

if __name__=='__main__':main()
