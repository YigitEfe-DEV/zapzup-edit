#!/usr/bin/env python3
import argparse,json,subprocess,sys
p=argparse.ArgumentParser(description='Summarize media streams using ffprobe');p.add_argument('input');a=p.parse_args()
try:
 r=subprocess.run(['ffprobe','-v','error','-show_format','-show_streams','-of','json',a.input],capture_output=True,text=True,check=True);d=json.loads(r.stdout)
 print(json.dumps({'path':a.input,'duration':float(d.get('format',{}).get('duration',0)),'format':d.get('format',{}).get('format_name'),'streams':[{'type':s.get('codec_type'),'codec':s.get('codec_name'),'width':s.get('width'),'height':s.get('height'),'fps':s.get('avg_frame_rate'),'sample_rate':s.get('sample_rate'),'channels':s.get('channels')} for s in d.get('streams',[])]},indent=2))
except Exception as e: print(f'probe failed: {e}',file=sys.stderr);sys.exit(1)
