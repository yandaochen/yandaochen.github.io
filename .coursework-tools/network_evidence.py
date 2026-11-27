"""Collect genuine measurements from a GitHub-hosted Linux experiment host.

Only the named public GitHub Pages site is requested. No login, cookies, or
personal machine traffic are used. Headless-browser screenshots are labelled as
webpage screenshots; command outputs are kept as raw text, not fake screenshots.
"""
from datetime import datetime,timezone
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import socket
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

URL='https://yandaochen.github.io/'
DOMAIN=urlsplit(URL).hostname
OUT=Path('.coursework-evidence')/os.environ.get('GITHUB_RUN_ID','manual')
OUT.mkdir(parents=True,exist_ok=True)

def run(name,command,timeout=30):
    started=time.perf_counter()
    try:
        result=subprocess.run(command,capture_output=True,text=True,timeout=timeout)
        record={'command':command,'returncode':result.returncode,'stdout':result.stdout,
                'stderr':result.stderr,'seconds':time.perf_counter()-started}
    except subprocess.TimeoutExpired as error:
        record={'command':command,'returncode':None,'stdout':str(error.stdout or ''),
                'stderr':'Timed out','seconds':time.perf_counter()-started}
    (OUT/(name+'.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
    (OUT/(name+'.txt')).write_text('$ '+' '.join(command)+'\n'+record['stdout']+record['stderr'],encoding='utf-8')
    return record

def main():
    context={'url':URL,'domain':DOMAIN,'timestamp_utc':datetime.now(timezone.utc).isoformat(),
             'host':'GitHub-hosted ubuntu-22.04 runner, not the student Windows laptop',
             'platform':platform.platform(),'source_commit':os.environ.get('GITHUB_SHA'),
             'run_id':os.environ.get('GITHUB_RUN_ID'),'measurements':{}}
    # A Pages build can finish after this independent workflow starts.
    for attempt in range(16):
        page=run('publication_check',['curl','--fail','--silent','--show-error',URL],20)
        if page['returncode']==0 and 'cw1-20261127' in page['stdout']:
            break
        if attempt==15:
            raise RuntimeError('The intended website build did not become live')
        time.sleep(15)
    addresses=sorted({item[4][0] for item in socket.getaddrinfo(DOMAIN,443,type=socket.SOCK_STREAM)})
    context['resolved_addresses']=addresses
    hosts=' or '.join('host '+value for value in addresses)
    capture_filter='port 53 or (('+hosts+') and (tcp port 443 or udp port 443 or icmp or icmp6))'
    # dumpcap can drop privileges; use an absolute world-searchable temp parent.
    capture_path=Path(tempfile.gettempdir())/('cw1-website-'+os.environ.get('GITHUB_RUN_ID','manual')+'.pcapng')
    capture_log=(OUT/'capture.log').open('w',encoding='utf-8')
    capture=subprocess.Popen(['sudo','dumpcap','-q','-i','any','-f',capture_filter,
                  '-a','duration:60','-w',str(capture_path)],stdout=capture_log,stderr=subprocess.STDOUT)
    time.sleep(2)
    try:
        context['measurements']['dns']=run('nslookup',['nslookup',DOMAIN],15)
        context['measurements']['ping']=run('ping',['ping','-c','4','-W','2',DOMAIN],20)
        context['measurements']['route']=run('traceroute',['traceroute','-n','-m','12','-q','1','-w','0.5',DOMAIN],20)
        context['measurements']['https']=run('https',['curl','--http2','--silent','--show-error','--location',
             '--output','/dev/null','--dump-header',str(OUT/'response_headers.txt'),
             '--write-out','%{json}',URL],30)
        try:
            context['https_timing']=json.loads(context['measurements']['https']['stdout'])
        except json.JSONDecodeError:
            context['https_timing']=None
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(headless=True)
            try:
                browser_checks=[]
                for name,width,height in [('desktop',1365,1000),('mobile',390,844)]:
                    page=browser.new_page(viewport={'width':width,'height':height},device_scale_factor=1)
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    cdp=page.context.new_cdp_session(page)
                    cdp.send('Network.enable')
                    responses=[]
                    cdp.on('Network.responseReceived',lambda event:responses.append({
                         key:event['response'].get(key) for key in ['url','status','protocol','remoteIPAddress',
                                                                   'remotePort','fromDiskCache','timing']}))
                    response=page.goto(URL,wait_until='networkidle',timeout=45000)
                    page.screenshot(path=str(OUT/(name+'.png')),full_page=True)
                    browser_checks.append({'viewport':name,'title':page.title(),'status':response.status,
                         'project_cards':page.locator('.card').count(),
                         'overflow':page.evaluate('document.documentElement.scrollWidth > innerWidth'),
                         'javascript_errors':errors,'network_responses':responses})
                    page.close()
                context['browser_checks']=browser_checks
            finally:
                browser.close()
    finally:
        try:
            capture.wait(timeout=65)
        except subprocess.TimeoutExpired:
            capture.terminate()
            capture.wait(timeout=10)
        capture_log.close()
        subprocess.run(['sudo','chmod','a+r',str(capture_path)],check=False)
        if capture_path.exists():
            shutil.copyfile(capture_path,OUT/'website.pcapng')
    if capture.returncode!=0 or not capture_path.exists():
        raise RuntimeError('Packet capture failed; inspect capture.log')
    fields=['frame.number','frame.time_relative','frame.len','ip.src','ip.dst',
            '_ws.col.Protocol','dns.qry.name','tcp.srcport','tcp.dstport','tls.handshake.type']
    command=['tshark','-r',str(capture_path),'-T','fields','-E','header=y','-E','separator=,','-E','quote=d']
    for name in fields:
        command+=['-e',name]
    packets=run('packets',command,30)
    (OUT/'packets.csv').write_text(packets['stdout'],encoding='utf-8')
    packet_rows=list(csv.DictReader(io.StringIO(packets['stdout'])))
    if packets['returncode']!=0 or not packet_rows:
        raise RuntimeError('No valid captured packets; inspect packets.txt')
    protocols={}
    for row in packet_rows:
        name=row.get('_ws.col.Protocol','')
        protocols[name]=protocols.get(name,0)+1
    context['capture']={'file':'website.pcapng','filter':capture_filter,'exit_code':capture.returncode,
                        'packets':len(packet_rows),'protocol_column_counts':protocols}
    (OUT/'summary.json').write_text(json.dumps(context,indent=2),encoding='utf-8')
    manifest=[]
    for path in sorted(OUT.iterdir()):
        if path.is_file():
            manifest.append({'path':path.name,'bytes':path.stat().st_size,
                             'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({'evidence_directory':str(OUT),'resolved_addresses':addresses,
                     'browser_checks':context.get('browser_checks'),'capture':context['capture']},indent=2))

if __name__=='__main__':
    main()
