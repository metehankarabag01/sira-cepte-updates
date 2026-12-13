"""Publish only an explicitly approved draft after independent asset and APK validation."""
import argparse,os,tempfile
from pathlib import Path
from release_tools import BASELINE_CODE,GitHub,GitHubError,download_asset,parse_tag,verify_artifacts

NAMES={'SiraCepte.apk','release.json','SHA256SUMS.txt'}
def asset_identity(release):
    assets=release.get('assets',[])
    if len(assets)!=3 or {item.get('name') for item in assets}!=NAMES:raise ValueError('Exactly APK, signed release.json and SHA256SUMS.txt must be present.')
    if any(item.get('state')!='uploaded' for item in assets):raise ValueError('Asset upload has not completed.')
    return sorted((a['name'],a['id'],a['size'],a.get('digest'),a.get('updated_at')) for a in assets)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository',required=True);parser.add_argument('--tag',required=True);parser.add_argument('--confirm',required=True)
    parser.add_argument('--sdk',required=True);parser.add_argument('--java',default='java');args=parser.parse_args()
    parse_tag(args.tag)
    if args.confirm!='PUBLISH '+args.tag:raise ValueError('Explicit confirmation must exactly match PUBLISH <tag>.')
    api=GitHub(args.repository,os.getenv('GH_TOKEN'));release=api.draft_for_tag(args.tag);identity=asset_identity(release)
    minimum=BASELINE_CODE
    try:minimum=max(minimum,parse_tag(api.json('GET','/releases/latest')['tag_name'])[1])
    except GitHubError as error:
        if error.status!=404:raise
    with tempfile.TemporaryDirectory(prefix='sira-verify-release-') as directory:
        for asset in release['assets']:
            limit=200_000_000 if asset['name']=='SiraCepte.apk' else 32768
            download_asset(api,asset,Path(directory)/asset['name'],limit)
        verify_artifacts(directory,args.sdk,args.java,expected_tag=args.tag,minimum_code=minimum)
        fresh=api.draft_for_tag(args.tag)
        if fresh['id']!=release['id'] or asset_identity(fresh)!=identity:raise ValueError('Draft changed during verification; publication stopped.')
        # The latest stable release may have advanced while verification ran.
        try:
            if parse_tag(api.json('GET','/releases/latest')['tag_name'])[1]>=parse_tag(args.tag)[1]:raise ValueError('A newer/equal version was published meanwhile.')
        except GitHubError as error:
            if error.status!=404:raise
        result=api.json('PATCH','/releases/'+str(release['id']),{'draft':False,'prerelease':False,'make_latest':'true'})
    if result.get('draft') is not False:raise ValueError('GitHub did not confirm publication.')
    print('Published verified release: '+result['html_url'])

if __name__=='__main__':main()
