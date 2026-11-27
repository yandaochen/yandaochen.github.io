"""Take genuine X11 screenshots of executed commands and Wireshark in CI.

This creates real application windows in a fresh virtual desktop on the Linux
experiment host. It does not draw or fabricate terminal/network output.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import time

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    scratch=Path(tempfile.mkdtemp(prefix='cw1-gui-'))
    env=dict(os.environ,DISPLAY=':101',QT_QPA_PLATFORM='xcb')
    log=(args.output/'gui_capture.log').open('w',encoding='utf-8')
    desktop=subprocess.Popen(['Xvfb',':101','-screen','0','1400x900x24','-nolisten','tcp'],
                              stdout=log,stderr=subprocess.STDOUT)
    terminal=wireshark=None
    try:
        for _ in range(50):
            if subprocess.run(['xdpyinfo'],env=env,capture_output=True).returncode==0:
                break
            time.sleep(.2)
        else:
            raise RuntimeError('Virtual desktop did not start')
        def screenshot(name):
            raw=scratch/(name+'.xwd')
            with raw.open('wb') as file:
                subprocess.run(['xwd','-root','-silent'],env=env,stdout=file,stderr=log,check=True)
            subprocess.run(['convert',str(raw),str(args.output/(name+'.png'))],check=True,
                           stdout=log,stderr=subprocess.STDOUT)
        marker=scratch/'commands.complete'
        command=('set -x; date -u; nslookup yandaochen.github.io; '
                 'ping -c 4 -W 2 yandaochen.github.io; '
                 'traceroute -n -m 12 -q 1 -w 0.5 yandaochen.github.io; '
                 'touch '+shlex.quote(str(marker)))
        terminal=subprocess.Popen(['xterm','-geometry','150x46+0+0','-fa','Monospace','-fs','12',
                   '-hold','-T','CSI205TC real network commands','-e','bash','-c',command],
                   env=env,stdout=log,stderr=subprocess.STDOUT)
        for _ in range(200):
            if marker.exists():
                break
            if terminal.poll() is not None:
                raise RuntimeError('Terminal window closed before commands completed')
            time.sleep(.2)
        else:
            raise RuntimeError('Terminal command demonstration timed out')
        time.sleep(.5)
        screenshot('network_commands')
        terminal.terminate()
        terminal.wait(timeout=10)
        wireshark=subprocess.Popen(['wireshark','-r',str(args.capture.resolve()),'-Y','dns || tcp || icmp'],
                     env=env,stdout=log,stderr=subprocess.STDOUT)
        window_tree=''
        for _ in range(100):
            if wireshark.poll() is not None:
                raise RuntimeError('Wireshark GUI failed to open; inspect gui_capture.log')
            window_tree=subprocess.run(['xwininfo','-root','-tree'],env=env,capture_output=True,text=True).stdout
            if 'Wireshark' in window_tree and args.capture.name in window_tree:
                break
            time.sleep(.2)
        else:
            raise RuntimeError('Could not verify a Wireshark window for the capture')
        time.sleep(2)
        screenshot('wireshark_packets')
        (args.output/'gui_window_tree.txt').write_text(window_tree,encoding='utf-8')
        (args.output/'gui_provenance.json').write_text(json.dumps({
             'host':'GitHub-hosted Ubuntu runner, fresh Xvfb desktop',
             'screenshots':['network_commands.png','wireshark_packets.png'],
             'source_capture':str(args.capture),'method':'xwd screenshot of actual xterm/Wireshark application windows',
             'rendered_log_mockups':False},indent=2),encoding='utf-8')
    finally:
        for process in [terminal,wireshark,desktop]:
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        log.close()

if __name__=='__main__':
    main()
