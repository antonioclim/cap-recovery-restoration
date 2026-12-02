"""Native editable ODG + matching SVG/PDF/1000-dpi PNG from one scene description."""
from pathlib import Path
import math,csv,json,sys,xml.etree.ElementTree as ET,zipfile
from odf.opendocument import OpenDocumentDrawing
from odf.style import Style, GraphicProperties, TextProperties, ParagraphProperties, PageLayout, PageLayoutProperties, MasterPage, DrawingPageProperties
from odf.draw import Page, Rect, Line, Ellipse, Frame, TextBox
from odf.text import P
import cairosvg
root=Path(__file__).resolve().parents[1]; out=root/'figures'; out.mkdir(exist_ok=True)
NAVY='#15394b'; BLUE='#3677a3'; TEAL='#007d77'; ORANGE='#b15b25'; BLACK='#20272d'; GREY='#59636d'; LIGHT='#e7eef1'; WHITE='#ffffff'; GRID='#cbd5da'
class Scene:
 def __init__(self,w,h):self.w=w;self.h=h;self.o=[]
 def rect(self,x,y,w,h,fill=WHITE,stroke='none',sw=.22):self.o.append(dict(kind='rect',x=x,y=y,w=w,h=h,fill=fill,stroke=stroke,sw=sw))
 def line(self,x,y,x2,y2,stroke=BLACK,sw=.22):self.o.append(dict(kind='line',x=x,y=y,x2=x2,y2=y2,stroke=stroke,sw=sw,fill='none'))
 def dot(self,x,y,r=1.0,fill=BLUE,stroke='none',sw=.2):self.o.append(dict(kind='ellipse',x=x-r,y=y-r,w=2*r,h=2*r,fill=fill,stroke=stroke,sw=sw))
 def text(self,x,y,t,pt=8.5,align='start',bold=False,color=BLACK,width=None):self.o.append(dict(kind='text',x=x,y=y,t=t,pt=pt,align=align,bold=bold,color=color,width=width or min(105,max(16,len(t)*pt*.20))))
 def export(self,name):
  stem=out/name; (stem.with_suffix('.json')).write_text(json.dumps({'width_mm':self.w,'height_mm':self.h,'objects':self.o},indent=2,ensure_ascii=False)+'\n')
  ns='http://www.w3.org/2000/svg'; ET.register_namespace('',ns); svg=ET.Element('{'+ns+'}svg',{'width':f'{self.w}mm','height':f'{self.h}mm','viewBox':f'0 0 {self.w} {self.h}'})
  # white page background (separate editable object in Draw as well)
  for v in [dict(kind='rect',x=0,y=0,w=self.w,h=self.h,fill=WHITE,stroke='none',sw=0)]+self.o:
   k=v['kind']; attrs={}
   if k=='text':
    attrs={'x':str(v['x']),'y':str(v['y']),'font-family':'Liberation Sans','font-size':str(v['pt']*25.4/72),'font-weight':'bold' if v['bold'] else 'normal','text-anchor':v['align'],'fill':v['color']}; el=ET.SubElement(svg,'{'+ns+'}text',attrs);el.text=v['t'];continue
   attrs={'fill':v['fill'],'stroke':v['stroke'],'stroke-width':str(v['sw'])}
   if k=='rect':attrs.update(x=str(v['x']),y=str(v['y']),width=str(v['w']),height=str(v['h']))
   elif k=='ellipse':attrs.update(cx=str(v['x']+v['w']/2),cy=str(v['y']+v['h']/2),rx=str(v['w']/2),ry=str(v['h']/2))
   else:attrs.update(x1=str(v['x']),y1=str(v['y']),x2=str(v['x2']),y2=str(v['y2']))
   ET.SubElement(svg,'{'+ns+'}'+k,attrs)
  ET.ElementTree(svg).write(stem.with_suffix('.svg'),encoding='utf-8',xml_declaration=True)
  # Generate PDF vector and PNG at nominal physical resolution, rounding upwards.
  cairosvg.svg2pdf(url=str(stem.with_suffix('.svg')),write_to=str(stem.with_suffix('.pdf')))
  png=stem.with_suffix('.png'); cairosvg.svg2png(url=str(stem.with_suffix('.svg')),write_to=str(png),output_width=math.ceil(self.w/25.4*1000),output_height=math.ceil(self.h/25.4*1000))
  from PIL import Image
  im=Image.open(png); im.save(png,dpi=(1000,1000),optimize=True)
  # All primitives are independent native drawing objects. No raster or embedded SVG.
  d=OpenDocumentDrawing(); pl=PageLayout(name='PL');pl.addElement(PageLayoutProperties(pagewidth=f'{self.w}mm',pageheight=f'{self.h}mm',margin='0mm',printorientation='landscape' if self.w>self.h else 'portrait'));d.automaticstyles.addElement(pl)
  dp=Style(name='DrawingPage',family='drawing-page');dp.addElement(DrawingPageProperties(backgroundsize='border',fill='solid',fillcolor=WHITE));d.styles.addElement(dp)
  mp=MasterPage(name='Standard',pagelayoutname=pl,stylename=dp);d.masterstyles.addElement(mp)
  page=Page(name='Figure',masterpagename=mp,stylename=dp);d.drawing.addElement(page)
  mm=lambda x:f'{x:.5f}mm'
  for i,v in enumerate([dict(kind='rect',x=0,y=0,w=self.w,h=self.h,fill=WHITE,stroke='none',sw=0)]+self.o):
   k=v['kind']; name_i=f'o{i:04d}'; st=Style(name=f'g{i}',family='graphic')
   if k=='text':
    st.addElement(GraphicProperties(fill='none',stroke='none',padding='0mm',paddingtop='0mm',paddingbottom='0mm',paddingleft='0mm',paddingright='0mm',textareahorizontalalign='left',textareaverticalalign='top',autogrowheight='false',autogrowwidth='false'))
    d.automaticstyles.addElement(st)
    from PIL import ImageFont
    font=ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSans-'+('Bold' if v['bold'] else 'Regular')+'.ttf',round(v['pt']*10)); text_width=font.getlength(v['t'])*25.4/720; width=max(v['width'],text_width+7); x=v['x']-text_width/2 if v['align']=='middle' else v['x']-text_width if v['align']=='end' else v['x']; y=v['y']-v['pt']*25.4/72*0.94+0.11
    f=Frame(stylename=st,name=name_i,x=mm(x),y=mm(y),width=mm(width),height=mm(v['pt']*25.4/72*1.65+2));tb=TextBox();f.addElement(tb)
    ps=Style(name=f'p{i}',family='paragraph');ps.addElement(ParagraphProperties(textalign='left',margin='0mm',lineheight='100%'));ps.addElement(TextProperties(fontfamily='Liberation Sans',fontsize=f"{v['pt']}pt",fontweight='bold' if v['bold'] else 'normal',color=v['color']));d.automaticstyles.addElement(ps);tb.addElement(P(stylename=ps,text=v['t']));page.addElement(f);continue
   gp={'fill':'none' if v['fill']=='none' else 'solid','stroke':'none' if v['stroke']=='none' else 'solid','strokewidth':mm(v['sw'])}
   if v['fill']!='none':gp['fillcolor']=v['fill']
   if v['stroke']!='none':gp['strokecolor']=v['stroke']
   st.addElement(GraphicProperties(**gp));d.automaticstyles.addElement(st)
   if k=='line': el=Line(stylename=st,name=name_i,x1=mm(v['x']),y1=mm(v['y']),x2=mm(v['x2']),y2=mm(v['y2']))
   else:el=(Rect if k=='rect' else Ellipse)(stylename=st,name=name_i,x=mm(v['x']),y=mm(v['y']),width=mm(v['w']),height=mm(v['h']))
   page.addElement(el)
  d.save(str(stem.with_suffix('.odg')))
  with zipfile.ZipFile(stem.with_suffix('.odg')) as z:
   
   if z.testzip(): raise ValueError('bad ODG CRC')
   content=ET.fromstring(z.read('content.xml')); draw='{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}'; 
   if list(content.iter(draw+'image')): raise ValueError('embedded image')
   shapes=sum(len(list(content.iter(draw+k))) for k in ['rect','line','ellipse','frame'])
   if shapes!=len(self.o)+1: raise ValueError('object count')
  return {'name':name,'objects':shapes,'text_objects':sum(v['kind']=='text' for v in self.o),'png_px':list(im.size),'mm':[self.w,self.h]}
reports=[]
# F1: two exact support catalogues, example of the two-cell compensation.
s=Scene(170,58)
s.text(5,5,'(a) Same lower-order counts; different full transversals',9.4,bold=True)
s.text(5,11,'Old (even parity)',8.5,bold=True,color=NAVY);s.text(86,11,'Updated (odd parity)',8.5,bold=True,color=NAVY)
old=['a₁ a₂ a₃','a₁ b₂ b₃','b₁ a₂ b₃','b₁ b₂ a₃']; new=['b₁ a₂ a₃','a₁ b₂ a₃','a₁ a₂ b₃','b₁ b₂ b₃']
for base,rows in [(5,old),(86,new)]:
 for i,t in enumerate(rows):
  y=13+i*5.7; s.rect(base,y,73,5.1,fill=LIGHT if i%2==0 else WHITE,stroke=GRID,sw=.16);s.text(base+3,y+3.7,t,8.5,bold=(base==5 and i==0))
s.line(82,9,82,36,GRID,.25)
s.text(5,40,'(b) Restore old obligation {a₁, a₂, a₃}',9.2,bold=True)
s.rect(5,43,41,10,fill='#e8f4f2',stroke=TEAL); s.text(7,47,'Observation 1: a₁',8,bold=True,color=TEAL);s.text(7,51,'Use a₁ b₂ a₃',8)
s.rect(52,43,44,10,fill='#e8f4f2',stroke=TEAL);s.text(54,47,'Observation 0: a₂, a₃',8,bold=True,color=TEAL);s.text(54,51,'Use b₁ a₂ a₃',8)
s.line(99,48,107,48,TEAL,.35);s.line(105,46.8,107,48,TEAL,.35);s.line(105,49.2,107,48,TEAL,.35)
s.text(109,46,'Two prepared rules',8.5,bold=True);s.text(109,50.2,'No lost rule reinstalled',8.2);s.text(109,54.2,'One probe + one slot',8.2,color=TEAL)
reports.append(s.export('F1_parity'))
# F2: logarithmic cost scale for analytic result.
s=Scene(83,61);s.text(2,5,'Exact installation cost',9.2,bold=True);x0,y0,x1,y1=12,48,79,10
for j in range(1,7):
 y=y0-(j-1)/5*(y0-y1);s.line(x0,y,x1,y,GRID,.17);s.text(x0-2,y+1,str(2**j),7.6,align='end',width=10)
s.line(x0,y0,x1,y0);s.line(x0,y0,x0,y1)
xs=[x0+2+i*(x1-x0-4)/5 for i in range(6)];
for i,x in enumerate(xs):s.text(x,52.3,str(i+2),7.8,align='middle',width=5)
for i in range(5):s.line(xs[i],y0-i/5*(y0-y1),xs[i+1],y0-(i+1)/5*(y0-y1),ORANGE,.5);s.line(xs[i],y0,xs[i+1],y0,TEAL,.5)
for i,x in enumerate(xs):s.dot(x,y0-i/5*(y0-y1),.85,ORANGE);s.rect(x-.7,y0-.7,1.4,1.4,TEAL)
s.text(47,57.5,'Regression order k',8,align='middle',width=45);s.text(15,9,'log₂ scale',7.4,color=GREY)
s.line(15,15,20,15,ORANGE,.5);s.dot(17.5,15,.8,ORANGE);s.text(22,16,'Rule additions',7.8);s.line(15,20,20,20,TEAL,.5);s.rect(16.8,19.3,1.4,1.4,TEAL);s.text(22,21,'Probe + slot',7.8)
reports.append(s.export('F2_cost'))
# F3: all paired median times; identical axes and equality diagonal.
rows=list(csv.DictReader((out/'data/paired_times.csv').open())); vals=[float(r[k]) for r in rows for k in ('U_ms','H_ms')]; lo=math.floor(math.log10(min(vals)));hi=math.ceil(math.log10(max(vals)))
s=Scene(83,79);s.text(2,4.7,'Proof-aware paired comparison',9.1,bold=True)
x0,y0,x1,y1=13,65,78,10
mx=lambda v:x0+(math.log10(v)-lo)/(hi-lo)*(x1-x0);my=lambda v:y0-(math.log10(v)-lo)/(hi-lo)*(y0-y1)
for p in range(lo,hi+1):
 v=10**p;x=mx(v);y=my(v);s.line(x,y0,x,y1,GRID,.17);s.line(x0,y,x1,y,GRID,.17);s.text(x,y0+4.4,f'{v:g}',7.3,align='middle',width=10);s.text(x0-1.6,y+1,f'{v:g}',7.3,align='end',width=10)
s.line(x0,y0,x1,y0);s.line(x0,y0,x0,y1);s.line(x0,y0,x1,y1,GREY,.3)
for r in rows:s.dot(mx(float(r['U_ms'])),my(float(r['H_ms'])),.85,BLUE,WHITE,.12)
s.text(3,8.4,'H (ms)',8,bold=True);s.text(46,75,'U (ms)',8,align='middle',width=20);s.text(16,14,'Above line: U faster',7.2,color=GREY);s.text(16,18,'60 designed cases',7.2,color=GREY)
reports.append(s.export('F3_paired'))
# F4: C-parity-4 results from raw-derived summary.
s=Scene(170,49);s.text(2,5,'Order four: successful trajectories are not preserved guarantees',9.3,bold=True)
recs={(r['case'],r['variant']):r for r in csv.DictReader((out/'data/native_summary.csv').open())}; x0=57;x1=151;lab=[('old','Old'),('base','Updated'),('probe_only','Probe only'),('slot_only','Slot only'),('rule_only','Rule additions'),('certified','Certified joint')]
for j,(key,label) in enumerate(lab):
 r=recs['C-parity-4',key]; y=9+j*5.6; s.text(2,y+3.3,label,8.3,bold=key=='certified');a=int(r['success'])/int(r['trials']);b=int(r['guaranteed'])/int(r['old_maxima']);
 for off,v,c in [(0,a,BLUE),(2.3,b,TEAL)]:
  s.rect(x0,y+off,x1-x0,1.85,LIGHT);s.rect(x0,y+off,(x1-x0)*v,1.85,c) if v else None
 s.text(x1+2,y+3.1,f'{int(a*100)} / {int(b*100)}%',7.7,width=17)
s.rect(2,44,5,2,BLUE);s.text(9,46,'Successful trajectories',8);s.rect(61,44,5,2,TEAL);s.text(68,46,'Old maximal obligations preserved',8)
reports.append(s.export('F4_native'))
(out/'EDITABILITY.json').write_text(json.dumps(reports,indent=2)+'\n');print(json.dumps(reports,indent=2))
