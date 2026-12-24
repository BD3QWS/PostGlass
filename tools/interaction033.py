"""Link a diagnostic main against the release UI and render objects on a private desktop."""
import subprocess,shutil,json
from pathlib import Path
from PIL import Image,ImageChops
p=Path('out/qa033');q=p/'interaction';q.mkdir(exist_ok=True)
for f in ['building.jpg']:shutil.copy2(p/f,q/f)
shutil.copytree(p/'atlas',q/'atlas',dirs_exist_ok=True)
source=Path('src/main.cpp').read_text('utf8')
driver=Path('tests/visual.inc').read_text('utf8')
driver=driver.replace('        SendMessageW(d,WM_COMMAND,IDCANCEL,0);',r"""
        if(!wcscmp(qaName,L"studio")){
            auto canvas=GetDlgItem(d,1165);
            RECT box{};GetClientRect(canvas,&box);
            int x=box.right/2,y=box.bottom/2-15;
            auto drag=[&](int dx,int dy){
                SendMessageW(canvas,WM_LBUTTONDOWN,MK_LBUTTON,MAKELPARAM(x,y));
                for(int i=1;i<=30;i++)SendMessageW(canvas,WM_MOUSEMOVE,MK_LBUTTON,MAKELPARAM(x+dx*i/30,y+dy*i/30));
                SendMessageW(canvas,WM_LBUTTONUP,0,MAKELPARAM(x+dx,y+dy));
            };
            auto snap=[&](const wchar_t* name){qaHost->capture(name);};
            SendMessageW(d,WM_COMMAND,1332,0);snap(L"baseline");
            drag(40,-20);SendMessageW(d,WM_TIMER,1300,0);snap(L"erase");
            SendMessageW(d,WM_COMMAND,1334,0);SendMessageW(d,WM_TIMER,1300,0);snap(L"undo");
            drag(40,-20);SendMessageW(d,WM_COMMAND,1333,0);drag(40,-20);SendMessageW(d,WM_TIMER,1300,0);snap(L"keep");
            SendMessageW(d,WM_COMMAND,1334,0);SendMessageW(d,WM_TIMER,1300,0);
            SendMessageW(d,WM_COMMAND,1334,0);SendMessageW(d,WM_TIMER,1300,0);
            SendMessageW(d,WM_COMMAND,1331,0);drag(18,14);snap(L"pan");
            for(int i=0;i<8;++i)SendMessageW(canvas,WM_MOUSEWHEEL,MAKEWPARAM(0,120),0);
            snap(L"zoom");
            for(int i=0;i<4;++i)SendMessageW(canvas,WM_MOUSEWHEEL,MAKEWPARAM(MK_SHIFT,120),0);
            snap(L"rotate");
            if(GetDlgItemInt(d,1306,nullptr,TRUE)!=140||GetDlgItemInt(d,1307,nullptr,TRUE)!=20||
                !GetDlgItemInt(d,1308,nullptr,TRUE)||!GetDlgItemInt(d,1309,nullptr,TRUE))ExitProcess(89);
        }
        SendMessageW(d,WM_COMMAND,IDCANCEL,0);""")
shutil.copy2('atlas/248.cpform',q/'248.cpform')
driver=driver.replace('        if(GetDlgItem(d,IDC_FILL_VALUE))',r"""
        if(!wcscmp(qaName,L"counter-fill")){
            if(SendDlgItemMessageW(d,IDC_FILL_NAMES,LB_GETCOUNT,0,0)!=19)ExitProcess(93);
            SetDlgItemTextW(d,IDC_FILL_VALUE,L"RD893919020CN");
            qaHost->capture(qaName);SendMessageW(d,WM_COMMAND,IDOK,0);return;
        }
        if(!wcscmp(qaName,L"counter-menu")){
            qaHost->capture(qaName);
            if(!GetDlgItem(d,1402))ExitProcess(91);
            SendMessageW(GetDlgItem(d,1402),BM_CLICK,0,0);return;
        }
        if(!wcscmp(qaName,L"business")){
            for(int n=33;n<=38;n++){
                SendDlgItemMessageW(d,IDC_MARK_STYLE,CB_SETCURSEL,n,0);
                SendMessageW(d,WM_COMMAND,MAKEWPARAM(IDC_MARK_STYLE,CBN_SELCHANGE),0);
                if(SendDlgItemMessageW(d,IDC_MARK_INK,CB_GETCOUNT,0,0)!=4)ExitProcess(92);
                SendDlgItemMessageW(d,IDC_MARK_INK,CB_SETCURSEL,3,0);
                SendMessageW(d,WM_COMMAND,MAKEWPARAM(IDC_MARK_INK,CBN_SELCHANGE),0);
                qaHost->capture((L"business"+std::to_wstring(n)).c_str());
            }
            SendMessageW(d,WM_COMMAND,IDOK,0);return;
        }
        if(GetDlgItem(d,IDC_FILL_VALUE))""").replace('            open(Action::LoadValues,L"fill");',r"""
            ui_.openExternalForm(L"248.cpform",GetTickCount());
            invoke(Action::Workbench);layout();capture(L"regular");
            open(Action::CounterMode,L"counter-menu");capture(L"counter");
            open(Action::LoadValues,L"counter-fill");capture(L"counter-applied");
            open(Action::PlacePostmark,L"business");
            ui_.proofState(dark);invoke(Action::Workbench);
            open(Action::LoadValues,L"fill");""")
(q/'pilot.cpp').write_text(source.replace('#include "../tests/visual.inc"',driver),'utf8')
build=Path('out/v30-x64')
compile,link=[x for x in subprocess.check_output(['ninja','-C',str(build),'-t','commands','PostalLabelStudio.exe']).decode('utf8').splitlines() if 'main.cpp' in x]
args=compile.split(' -MD ')[0].split()
subprocess.run(args+['-I'+str(Path('src').resolve()),'-c',str(q/'pilot.cpp'),'-o',str(q/'pilot.obj')],check=True)
args=link.split('&&')[1].strip().split()
args=[str((q/'pilot.obj').resolve()) if a.endswith('/main.cpp.obj') else str((q/'PostalLabelStudio.exe').resolve()) if a=='PostalLabelStudio.exe' else a for a in args if '--out-implib' not in a]
subprocess.run(args,cwd=build,check=True)
exec(Path('tools/visual031.py').read_text('utf8').replace('out/qa031','out/qa033/interaction').replace('45000','150000'))
result={}
for theme in ['dark','light']:
 def area(tag):
  im=Image.open(q/f'{theme}-{tag}.png').convert('RGB')
  w,h=im.size
  return im.crop((round(.52*w),round(.17*h),round(.86*w),round(.72*h)))
 for x,y in [('baseline','erase'),('baseline','undo'),('erase','keep'),('baseline','pan'),('pan','zoom'),('zoom','rotate')]:
  n=sum(1 for a in ImageChops.difference(area(x),area(y)).get_flattened_data() if any(a))
  result[theme+'-'+y]=n
print(result)
(p/'interaction.json').write_text(json.dumps(result,indent=2))
assert all((v==0)==k.endswith('undo') for k,v in result.items())

