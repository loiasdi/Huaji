from ds_store import DSStore
from mac_alias import Alias
from pathlib import Path
r=Path('mnt').resolve()
alias=Alias.for_file(str(r/'.background/layout.png'))
# Finder should use the installed volume, never the builder's mount point.
alias.volume.posix_path=b'/Volumes/'+alias.volume.name
bg=alias.to_bytes()
with DSStore.open(str(r/'.DS_Store'),'w+') as ds:
    ds['.']['bwsp']={'ContainerShowSidebar':False,'ShowSidebar':False,'ShowTabView':False,'ShowToolbar':False,'ShowStatusBar':False,'ShowPathbar':False,'WindowBounds':'{{180, 160}, {640, 400}}','PreviewPaneVisibility':False}
    ds['.']['vSrn']=('long',1)
    ds['.']['vstl']=('type',b'icnv')
    ds['.']['icvp']={'viewOptionsVersion':1,'backgroundType':2,'backgroundImageAlias':bg,'iconSize':90.0,'textSize':14.0,'gridSpacing':100.0,'gridOffsetX':0.0,'gridOffsetY':0.0,'arrangeBy':'none','labelOnBottom':True,'showItemInfo':False,'showIconPreview':True}
    for key,xy in [('画迹.app',(155,193)),('Applications',(485,193)),('使用说明.txt',(320,328))]:
        ds[key]['Iloc']=xy
