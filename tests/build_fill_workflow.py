from pathlib import Path
import os,subprocess
os.chdir('out/phase6-x64')
n=Path(os.environ['TEMP'])/'postal-label-build-tools/bin/ninja.exe'
c=subprocess.check_output([n,'-t','commands','PostalLabelStudio']).decode().splitlines()
compile=next(x for x in c if ' -c ' in x and 'main.cpp.obj' in x).split(' -MD ')[0].split()
link=c[-1].split(' && ')[1].split()
subprocess.run(compile+['-I../../src','-I../../resources','-I../../third_party/json','-O0','-c','../../tests/fill_workflow.cpp','-o','fillWorkflow.obj'],check=True)
link[link.index('-o')+1]='fillWorkflow.exe'
subprocess.run(['fillWorkflow.obj' if x.endswith('/main.cpp.obj') else x for x in link if x!='-mwindows'],check=True)
