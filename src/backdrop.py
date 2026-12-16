from PIL import Image,ImageDraw,ImageFont
s=2
im=Image.new('RGB',(640*s,400*s),'#f4f8f7')
d=ImageDraw.Draw(im)
def line(t,y,n,ink,bold=False):
    font=ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',n*s,index=int(bold))
    d.text((320*s,y*s),t,font=font,anchor='mm',fill=ink)
line('安装画迹',53,27,'#133f3b',True)
line('将左侧的画迹拖到右侧的应用程序文件夹',94,15,'#476a66')
d.line([(277*s,196*s),(361*s,196*s)],fill='#16877d',width=4*s)
d.line([(343*s,178*s),(361*s,196*s),(343*s,214*s)],fill='#16877d',width=4*s,joint='curve')
d.line([(62*s,287*s),(578*s,287*s)],fill='#cfdfdc',width=s)
im.resize((640,400),Image.Resampling.LANCZOS).save('staging/.background/layout.png')
