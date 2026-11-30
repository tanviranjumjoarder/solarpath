from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.lib.enums import TA_CENTER
from pathlib import Path
import math
OUT=Path(__file__).resolve().parents[1] / 'docs/report/out/SolarPath_Checkpoint_2_Short_Report.pdf'
OUT.parent.mkdir(parents=True, exist_ok=True)
c=canvas.Canvas(str(OUT),pagesize=(612,792),pageCompression=1)
c.setTitle('SolarPath - Checkpoint 2 Progress Report')
c.setAuthor('Tanvir Anjum Joarder')
ink='#172D2A'; muted='#53635F'; green='#17614F'; pale='#EDF5F1'; line='#D7E3DC'; gold='#C28B2D'
styles={
 'body':ParagraphStyle('body',fontName='Helvetica',fontSize=9.5,leading=13,textColor=HexColor(ink),spaceAfter=0),
 'small':ParagraphStyle('small',fontName='Helvetica',fontSize=8.3,leading=11.3,textColor=HexColor(muted)),
 'box':ParagraphStyle('box',fontName='Helvetica',fontSize=9,leading=12,textColor=HexColor(ink),alignment=TA_CENTER),
}
y=0

def para(text,x=48,width=516,kind='body',gap=8):
 global y
 p=Paragraph(text,styles[kind]);w,h=p.wrap(width,700);p.drawOn(c,x,y-h);y-=h+gap

def heading(text):
 global y
 c.setFillColor(HexColor(green));c.setFont('Helvetica-Bold',12);c.drawString(48,y-12,text);y-=24

def start(n,kicker,title):
 global y
 c.setFillColor(HexColor(green));c.rect(0,780,612,12,fill=1,stroke=0)
 c.setFillColor(HexColor(ink));c.setFont('Helvetica-Bold',10);c.drawString(48,765,'Tanvir Anjum Joarder')
 c.setFont('Helvetica',9);c.drawRightString(564,765,'Z number: Z23981706')
 c.setFillColor(HexColor(muted));c.setFont('Helvetica',9);c.drawString(48,750,'Software Engineering | CEN5035 / CEN4010 | Fall 2026')
 c.setFillColor(HexColor(green));c.setFont('Helvetica-Bold',8);c.drawString(48,732,'SOLARPATH  /  CHECKPOINT 2')
 c.setFillColor(HexColor(muted));c.setFont('Helvetica',8);c.drawRightString(564,732,'Working draft | Plan and progress')
 c.setFillColor(HexColor(ink));c.setFont('Helvetica-Bold',22);c.drawString(48,712,title)
 c.setFillColor(HexColor(muted));c.setFont('Helvetica',9);c.drawString(48,692,kicker)
 c.setStrokeColor(HexColor(line));c.line(48,676,564,676)
 c.line(48,44,564,44);c.setFont('Helvetica',8);c.drawString(48,29,'Tanvir Anjum Joarder | CEN5035 / CEN4010 | Fall 2026');c.drawRightString(564,29,f'{n} / 3')
 y=660

def box(x,top,w,h,text,fill=pale):
 c.setFillColor(HexColor(fill));c.setStrokeColor(HexColor(line));c.roundRect(x,top-h,w,h,7,fill=1,stroke=1)
 p=Paragraph(text,styles['box']);_,ph=p.wrap(w-16,h);p.drawOn(c,x+8,top-h+(h-ph)/2)

def arrow(x1,y1,x2,y2,dash=False):
 c.setStrokeColor(HexColor(green));c.setFillColor(HexColor(green));c.setLineWidth(1.2)
 if dash:c.setDash(3,3)
 c.line(x1,y1,x2,y2);c.setDash()
 a=math.atan2(y2-y1,x2-x1);s=5
 p=c.beginPath();p.moveTo(x2,y2);p.lineTo(x2-s*math.cos(a-.5),y2-s*math.sin(a-.5));p.lineTo(x2-s*math.cos(a+.5),y2-s*math.sin(a+.5));p.close();c.drawPath(p,fill=1,stroke=0)

def label(text,x,yy):
 c.setFillColor(HexColor(muted));c.setFont('Helvetica',7.5);c.drawCentredString(x,yy,text)

def end():
 assert y>=55, y
 c.showPage()


def card(x,top,w,h,num,title,detail,status,mode='built'):
 colors={'built':('#EDF5F1','#17614F'), 'improving':('#FFF6E6','#855B13'), 'next':('#F0F3F7','#536475')}
 bg,accent=colors[mode]
 c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor(line));c.roundRect(x,top-h,w,h,9,fill=1,stroke=1)
 c.setFillColor(HexColor(accent));c.circle(x+22,top-24,12,fill=1,stroke=0)
 c.setFillColor(white);c.setFont('Helvetica-Bold',10);c.drawCentredString(x+22,top-27,str(num))
 p=Paragraph('<b>'+title+'</b>',styles['body']);_,ph=p.wrap(w-60,60);p.drawOn(c,x+43,top-17-ph)
 p=Paragraph(detail,styles['body']);_,ph=p.wrap(w-28,100);p.drawOn(c,x+14,top-49-ph)
 c.setFillColor(HexColor(accent));c.setFont('Helvetica-Bold',8);c.drawString(x+14,top-h+14,status.upper())

def route(points):
 c.setStrokeColor(HexColor(green));c.setLineWidth(1.3)
 for a,b in zip(points[:-2],points[1:-1]):c.line(*a,*b)
 arrow(*points[-2],*points[-1])

start(1,'A simpler way to prepare and review solar project documents','SolarPath: plan and progress')
para('<b>Project:</b> Evidence Readiness Review for Residential Solar Interconnection')
heading('The problem we are solving')
para('Before a solar installation package is submitted to FPL, someone must check that the required documents are present and that details agree across them. Missing permit records, different addresses, and outdated equipment details can create extra work and repeated follow-up.')
para('SolarPath brings those files, checks, and follow-up tasks into one place. The coordinator organizes the package; the reviewer checks the evidence and decides whether it is internally ready. City and FPL approval remain outside the app.')
heading('Our progress at a glance')
para('The foundation and main app features are in place. The current focus is broader testing, usability checks, and demonstration preparation. The tracker shows stages, not a percentage of completion.',kind='small',gap=14)
t=y
card(48,t,156,127,1,'Understand the need','Identify the missing-file and conflicting-detail problems.','Defined')
card(228,t,156,127,2,'Plan the solution','List the users, required features, and review rules.','Documented')
card(408,t,156,127,3,'Design the app','Map the screens, stored information, and review steps.','Designed')
arrow(204,t-63,228,t-63);arrow(384,t-63,408,t-63)
card(48,t-157,156,127,4,'Build the prototype','Upload files, check details, assign tasks, and review results.','Working locally')
card(228,t-157,156,127,5,'Test and improve','Fix errors and make the screens easier to use.','In progress','improving')
card(408,t-157,156,127,6,'Prepare the release','Finish user guidance, wider checks, and the demonstration.','Next','next')
route([(486,t-127),(486,t-142),(36,t-142),(36,t-220),(48,t-220)])
arrow(204,t-220,228,t-220);arrow(384,t-220,408,t-220)
y=t-299
para('Figure 1. Project tracker. Stages 1-4 have a working baseline. Testing continues, and release preparation is still ahead.',kind='small')
heading('Checkpoint 2 improvements')
para('Demo setup now reuses existing projects and keeps their documents and review work. Separate demo commands protect the normal workspace, and the instructions no longer delete app data. A new regression test checks repeated setup. A submission guide brings setup, demonstration steps, and known limits together.')
end()

start(2,'From a folder of PDFs to a checked package','How a project moves through the app')
para('The six main steps below are implemented in the local prototype. Each step helps the coordinator or reviewer answer a practical question before accepting the package as internally ready.',gap=16)
t=y
card(48,t,240,117,1,'Add the project and files','Who is this project for, and do we have the right PDF documents?','Built')
card(324,t,240,117,2,'Read the key details','The app finds values such as addresses and equipment details, with links to their pages.','Built')
arrow(288,t-58,324,t-58)
card(324,t-150,240,117,3,'Spot missing or conflicting details','The app flags missing evidence and differences between documents.','Built')
card(48,t-150,240,117,4,'Check the evidence and follow up','The reviewer checks the source. The coordinator assigns missing work to an owner.','Built')
arrow(444,t-117,444,t-150);arrow(324,t-208,288,t-208)
card(48,t-300,240,117,5,'Confirm internal readiness','The reviewer accepts only after the required checks and review decisions are satisfied.','Built')
card(324,t-300,240,117,6,'Save the report and history','Keep a record of the decision and the evidence used. New revisions require another review.','Built')
arrow(168,t-267,168,t-300);arrow(288,t-358,324,t-358)
y=t-432
para('Figure 2. Follow the arrows: 1 → 2 → 3 → 4 → 5 → 6.'.replace('→','>'),kind='small',gap=12)
heading('When something is not ready')
para('<b>A file is missing or a detail is wrong:</b> return to the documents, resolve the issue, and review again. Closing a task alone does not remove a document problem.')
para('<b>A document changes after acceptance:</b> the earlier report is preserved, but the package must be checked again. An internal report does not mean FPL or the city has approved the installation.')
end()

start(3,'How it runs, what we have checked, and what comes next','Current build and next steps')
heading('A simple view of the system')
t=y
box(48,t,516,45,'<b>People use the website</b><br/>Coordinators organize files. Reviewers check evidence. Admins manage settings.')
box(48,t-71,516,48,'<b>The app manages the work</b><br/>Read documents, check rules, track tasks, and save review decisions.')
arrow(306,t-45,306,t-71)
box(48,t-145,243,58,'<b>Keep the evidence</b><br/>Project records, document versions,<br/>reports, and activity history')
box(321,t-145,243,58,'<b>Read document details</b><br/>Built-in reader works today.<br/>Optional AI still needs live testing.')
arrow(170,t-119,170,t-145);arrow(442,t-119,442,t-145)
y=t-217
para('Figure 3. The website, app, and stored files currently run on the same computer. The implementation uses Python/FastAPI, SQLite, and HTML/CSS/JavaScript.',kind='small')
heading('What we have checked')
para('Fresh validation: <b>372 tests passed across the suite and targeted rerun</b>; 2 source-cache checks were skipped. Domain coverage: <b>96.60%</b>. The browser workflow and new demo regression passed.')
para('The recorded evaluation on six synthetic projects matched 366/369 legible values (99.2%), missed one expected flag, and produced one false flag. No false-ready result occurred in those six projects. This does not establish real-document accuracy.')
heading('What we will do next')
para('<b>1. Broaden validation.</b> Try more varied documents and collect user feedback. Current test files are synthetic, so real-document accuracy is not yet established.')
para('<b>2. Improve usability.</b> Check accessibility more thoroughly and refine any confusing screens or messages.')
para('<b>3. Finish optional checks.</b> Test live AI assistance when access is available and verify the Docker setup. AI suggestions will still require human review.')
para('<b>4. Prepare a clear handover.</b> Add the two missing classes to the detailed model, regenerate its diagrams, and rehearse the full demonstration. The setup and submission guides are now available.')
heading('Project access')
para('<b>GitHub:</b> <link href="https://github.com/tanviranjumjoarder/solarpath" color="#17614F">github.com/tanviranjumjoarder/solarpath</link><br/><b>Local app:</b> http://127.0.0.1:8000/ui<br/>For a separate demo: <font name="Courier">make demo-setup</font>, then <font name="Courier">make demo-run</font>.<br/>Normal workspace: <font name="Courier">make run</font>. The prototype is not publicly hosted.',gap=0)
end();c.save();print(OUT);print(OUT.stat().st_size)
