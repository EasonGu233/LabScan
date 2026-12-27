import ctypes as ct,uuid,msilib as m
from pathlib import Path
from msilib import schema,sequence
from scripts.generate_guide import guide
project = Path(__file__).resolve().parents[1]
root=project / 'dist' / 'LabScan98'
exe=root/'LabScan98.exe'
out=root.with_name('LabScan-9.8-x64.msi')
manual=out.with_name('LabScan-9.8-Guide.html')
guide(manual)
product='{78589330-A3AA-458B-B288-463F841D800F}'
assert m.AMD64 and exe.exists()
db=m.init_database(str(out),schema,'LabScan 9.8',product,'9.8.0','LabScan')
db.Close()
cp=project / 'build' / 'zh98.idt'
cp.parent.mkdir(exist_ok=True)
cp.write_bytes(b'\r\n\r\n936\t_ForceCodepage\r\n')
dll=ct.windll.msi
handle=ct.c_uint()
assert not dll.MsiOpenDatabaseW(str(out.resolve()),1,ct.byref(handle))
assert not dll.MsiDatabaseImportW(handle,str(cp.parent),cp.name)
assert not dll.MsiDatabaseCommit(handle)
dll.MsiCloseHandle(handle)
db=m.OpenDatabase(str(out),m.MSIDBOPEN_TRANSACT)
si=db.GetSummaryInformation(20)
si.SetProperty(m.PID_WORDCOUNT,10)
si.SetProperty(m.PID_PAGECOUNT,500)
si.SetProperty(m.PID_TEMPLATE,'x64;2052')
si.Persist()
def add(table,*rows):
    m.add_data(db,table,list(rows))
db.OpenView("UPDATE ~Property~ SET ~Value~='2052' WHERE ~Property~='ProductLanguage'".replace('~',chr(96))).Execute(None)
add('Property',('INSTALLLEVEL','1'),('ARPNOMODIFY','1'),('DefaultUIFont','Normal'),('DESKLINK','1'),('MENULINK','1'),('SecureCustomProperties','INSTALLDIR;DESKLINK;MENULINK'))
add('InstallUISequence',('Setup','NOT Installed',1100),('Progress',None,1250),('Done',None,-1))
add('TextStyle',('Normal','Microsoft YaHei UI',9,0,None),('Heading','Microsoft YaHei UI',13,6113536,1))
add('CheckBox',('DESKLINK','1'),('MENULINK','1'))
def dlg(name,first,default,cancel,attr=3,h=260):
    return m.Dialog(db,name,50,50,400,h,attr,'LabScan 9.8 安装向导',first,default,cancel)
s=dlg('Setup','Path','Install','Cancel')
s.text('Title',18,12,360,25,3,'{\\Heading}安装 LabScan 9.8')
s.text('Intro',18,42,360,21,3,'本机离线检验工作台    /    Windows 64 位    /    当前用户')
s.line('Top',18,65,364,1)
s.text('Location',18,76,360,18,3,'安装位置（请选择可写的独立文件夹，预留 400 MB）')
s.control('Path','PathEdit',18,98,296,20,3,'INSTALLDIR',None,'Browse',None)
s.pushbutton('Browse',320,98,62,20,3,'浏览...','Desktop').event('SpawnDialog','Folders')
s.checkbox('Desktop',18,132,350,18,3,'DESKLINK','创建桌面快捷方式','Start')
s.checkbox('Start',18,154,350,18,3,'MENULINK','在开始菜单创建快捷方式','Install')
s.text('Help',18,184,365,32,3,'安装目录内附操作指南、核对说明和卸载入口。请勿选择已有免安装版的目录。')
s.line('Bottom',18,218,364,1)
go=s.pushbutton('Install',232,228,70,21,3,'安装','Cancel')
go.event('SetTargetPath','INSTALLDIR','1',1)
go.event('[DESKLINK]','0','NOT DESKLINK',2)
go.event('[MENULINK]','0','NOT MENULINK',3)
go.event('EndDialog','Return','1',4)
s.pushbutton('Cancel',310,228,72,21,3,'取消','Path').event('EndDialog','Exit')
b=dlg('Folders','Drive','OK','Back')
b.control('Drive','DirectoryCombo',15,14,290,20,3|0x70000,'INSTALLDIR',None,'Up',None)
b.pushbutton('Up',313,14,72,20,3,'上一级','List').event('DirectoryListUp','0')
b.control('List','DirectoryList',15,40,370,125,3,'INSTALLDIR',None,'Path',None)
b.control('Path','PathEdit',15,174,370,20,3,'INSTALLDIR',None,'New',None)
b.pushbutton('New',15,219,88,21,3,'新建文件夹','OK').event('DirectoryListNew','0')
ok=b.pushbutton('OK',232,219,70,21,3,'确定','Back')
ok.event('SetTargetPath','INSTALLDIR','1',1)
ok.event('EndDialog','Return','1',2)
b.pushbutton('Back',313,219,72,21,3,'取消','Drive').event('EndDialog','Reset')
p=dlg('Progress','Title',None,None,1,125)
p.text('Title',18,15,365,26,3,'{\\Heading}正在处理 LabScan 9.8')
p.text('Action',18,49,365,20,3,'请稍候...').mapping('ActionText','Text')
p.control('Bar','ProgressBar',18,78,364,14,1,None,None,None,None).mapping('SetProgress','Progress')
e=dlg('Done','Finish','Finish','Finish',3,145)
e.text('Title',18,14,360,25,3,'{\\Heading}操作已完成')
e.text('Body',18,50,360,40,3,'感谢使用 LabScan 9.8。首次使用时，可在程序中按 F1 查看教程。')
e.pushbutton('Finish',308,106,72,22,3,'完成','Finish').event('EndDialog','Return')
for seq in ['InstallExecuteSequence','InstallUISequence','AdminExecuteSequence','AdminUISequence','AdvtExecuteSequence']:
    m.add_data(db,seq,[r for r in getattr(sequence,seq) if r[2]>0])
cab=m.CAB('Offline.cab')
d=m.Directory(db,cab,None,str(root),'TARGETDIR','SourceDir')
local=m.Directory(db,cab,d,'','LocalAppDataFolder','.')
app=m.Directory(db,cab,local,'','INSTALLDIR','LabScan98')
for name in ['DesktopFolder','ProgramMenuFolder','SystemFolder']:
    m.Directory(db,cab,d,'',name,'.')
feat=m.Feature(db,'Main','LabScan98','Offline workstation',1)
seqno=0
def add_tree(folder):
    global seqno
    for p in sorted(Path(folder.absolute).iterdir()):
        seqno+=1
        if p.is_dir():
            short=folder.make_short(p.name)
            add_tree(m.Directory(db,cab,folder,p.name,'D'+str(seqno),short+'|'+p.name))
        else:
            assert p.suffix.lower() not in {'.xlsx','.labscan','.png','.jpg','.jpeg','.bmp','.webp'}
            key='C'+str(seqno)
            uid=uuid.uuid5(uuid.UUID(product),p.relative_to(root).as_posix())
            folder.start_component(key,feat,0,p.name,'{'+str(uid)+'}')
            fid=folder.add_file(p.name)
            if p==exe:
                add('Shortcut',('Uninstall','INSTALLDIR','REMOVE|卸载 LabScan 9.8',key,'[SystemFolder]msiexec.exe','/x '+product,'卸载 LabScan 9.8',None,None,None,1,'SystemFolder'))
                for prop,place in [('DESKLINK','DesktopFolder'),('MENULINK','ProgramMenuFolder')]:
                    add('Component',(prop,m.gen_uuid(),place,260,prop+' = "1"',prop+'Key'))
                    add('Registry',(prop+'Key',1,r'Software\LabScan\Setup98',prop,'1',prop))
                    add('FeatureComponents',('Main',prop))
                    add('Shortcut',(prop+'Link',place,'LABSCAN9|LabScan 9.8',prop,'[#'+fid+']',None,'LabScan 9.8',None,None,None,1,'INSTALLDIR'))
add_tree(app)
app.start_component('Guide',feat,0,'Guide.html')
fid=app.add_file('Guide.html',str(manual.resolve()))
add('Shortcut',('Manual','INSTALLDIR','HELP98|操作指南与核对说明','Guide','[#'+fid+']',None,'LabScan 操作指南',None,None,None,1,'INSTALLDIR'))
cab.commit(db)
db.Commit()
db.Close()
print(out,len(cab.files),out.stat().st_size)

