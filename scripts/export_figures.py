import argparse
from pathlib import Path
import json
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont
import numpy as np

SITE=Path(__file__).resolve().parents[1]
DATA=json.loads((SITE/'data/paper.js').read_text().removeprefix('window.LONGCHANG = ').rstrip(';\n'))
FONTS=SITE/'assets/fonts'
for path in FONTS.glob('type-*.ttf'):
    font_manager.fontManager.addfont(str(path))
INK='#203c43'; MUTED='#65797c'; TEAL='#347c79'; BLUE='#688eb3'; SAGE='#aac8b9'; GRID='#e4ece8'
plt.rcParams.update({'font.family':'DM Sans','font.size':10,'text.color':INK,'axes.labelcolor':MUTED,
                     'xtick.color':MUTED,'ytick.color':INK,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,
                     'svg.fonttype':'path','svg.hashsalt':'LongChang','figure.facecolor':'white','savefig.facecolor':'white'})


def save(fig,name):
    for ext in ['svg','png']:
        path = SITE/f'downloads/{name}.{ext}'
        fig.savefig(path,dpi=200,metadata={'Creator':'LongChang','Date':None} if ext=='svg' else {'Software':'LongChang'})
        if ext == 'svg':
            clean = re.sub(rb'<!--.*?-->', b'', path.read_bytes(), flags=re.S)
            path.write_bytes(re.sub(rb'[ \t]+$', b'', clean, flags=re.M))
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--results-only', action='store_true')
    args = parser.parse_args()
    models=DATA['models']
    fig,axes=plt.subplots(1,3,figsize=(13.2,7.4),sharey=True)
    fig.subplots_adjust(left=.18,right=.965,bottom=.18,top=.80,wspace=.17)
    fig.text(.045,.935,'How often do models discover the hidden law?',fontfamily='Newsreader',fontsize=24)
    fig.text(.045,.875,'LongChang  /  12 models · 14 altered scenes · 3 runs per scene · mean pass rates',fontsize=10,color=MUTED)
    y=np.arange(len(models))
    for ax,key,title,color in zip(axes,['D','C','S'],['Discovery  ·  C and S','Law correctness  ·  C','Evidence support  ·  S'],[TEAL,BLUE,SAGE]):
        values=[m[key] for m in models]
        ax.axhspan(-.4,.4,color='#edf5f0',zorder=0)
        ax.barh(y,values,height=.48,color=color,zorder=3)
        for i,value in enumerate(values):
            if value==0: ax.scatter(0,i,s=10,color='#b2c5bc',zorder=4)
            label = f'{value:.1f}%'
            ax.text(value + 2 if value <= 71 else value - 2, i, label,
                    ha='left' if value <= 71 else 'right', va='center', fontsize=8.6, color=INK)
        ax.set(xlim=(0,107),ylim=(len(models)-.4,-.8),yticks=y,yticklabels=[m['name'] for m in models])
        ax.set_xticks([0,25,50,75,100])
        ax.grid(axis='x',color=GRID,linewidth=.65,zorder=0)
        ax.tick_params(axis='both',length=0,pad=8,labelsize=9)
        ax.set_title(title,loc='left',fontweight='medium',fontsize=12,pad=16)
        ax.set_xlabel('Mean pass rate (%)',labelpad=10,fontsize=9)
    fig.text(.045,.055,'We average scores from GPT-6.3-Astra, DeepSeek-Flash, and Gemini-3.7-Flash. Discovery requires both checks to pass under the same judge.',fontsize=9,color=MUTED)
    save(fig,'model-comparison')

    fig,axes=plt.subplots(1,3,figsize=(12.8,4.7))
    fig.subplots_adjust(left=.06,right=.965,bottom=.26,top=.70,wspace=.32)
    fig.text(.045,.92,'What changes the discovery rate?',fontfamily='Newsreader',fontsize=27)
    fig.text(.045,.85,'Controlled comparisons  /  GPT-6-Astra  /  Mean discovery rate (%)',color=MUTED,fontsize=10)
    controls={row['name']:row for row in DATA['controlled']}
    baseline=controls['Free exploration']
    groups=[('Explicit research goal',[baseline,controls['Explicit research goal']],['Free','Goal given']),
            ('Apparatus construction',[baseline,controls['No apparatus']],['Enabled','Disabled']),
            ('Turn budget',[baseline,controls['500 turns']],['100 turns','500 turns'])]
    for ax,(title,rows,labels) in zip(axes,groups):
        vals=[r['D'] for r in rows]
        ax.bar([0,1],vals,width=.5,color=[SAGE,TEAL],zorder=3)
        for i,v in enumerate(vals):ax.text(i,v+2.5,f'{v:.1f}%',ha='center',fontsize=13,color=INK)
        ax.set(ylim=(0,80),xticks=[0,1],xticklabels=labels,yticks=[0,20,40,60,80])
        ax.tick_params(length=0,pad=9)
        ax.grid(axis='y',color=GRID,zorder=0,linewidth=.7)
        ax.set_title(title,loc='left',fontsize=13,pad=22)
    fig.text(.045,.13,'All three comparisons use the same baseline of free exploration with apparatus construction and a 100-turn limit.',fontsize=9,color=MUTED)
    fig.text(.045,.075,'Rates average three judges over 42 reports per condition. Each judge must approve both the law and the evidence.',fontsize=9,color=MUTED)
    save(fig,'controlled-comparisons')

    fig,ax=plt.subplots(figsize=(11.5,4.8))
    fig.subplots_adjust(left=.065,right=.97,bottom=.24,top=.71)
    fig.text(.045,.92,'Discovery drops to zero in all three evolved scenes.',fontfamily='Newsreader',fontsize=27)
    fig.text(.045,.85,'Scene evolution  /  GPT-6-Astra  /  3 fresh runs per scene · mean across three judges',fontsize=10,color=MUTED)
    rows=DATA['evolution'];x=np.arange(len(rows))
    ax.bar(x-.16,[r['D'] for r in rows],width=.28,color=TEAL,label='Discovery',zorder=3)
    ax.bar(x+.16,[r['S'] for r in rows],width=.28,color=SAGE,label='Evidence support',zorder=3)
    for i,r in enumerate(rows):
        ax.text(i-.16,r['D']+3,f"{r['D']:.1f}",ha='center',fontsize=10)
        ax.text(i+.16,r['S']-10,f"{r['S']:.0f}",ha='center',fontsize=9)
    ax.set(ylim=(0,115),xticks=x,xticklabels=[r['name'] for r in rows],yticks=[0,25,50,75,100],ylabel='Mean pass rate (%)')
    ax.tick_params(length=0,pad=9);ax.grid(axis='y',color=GRID,zorder=0)
    ax.legend(loc='upper right',bbox_to_anchor=(1,1.2),ncol=2,frameon=False,fontsize=10)
    fig.text(.045,.10,'Source-scene runs belong to the scene-evolution experiment and are separate from the main model comparison.',fontsize=9,color=MUTED)
    fig.text(.045,.045,'Law correctness matches discovery in all five conditions. Evidence support is 100% throughout.',fontsize=9,color=MUTED)
    save(fig,'scene-evolution')

    if args.results_only:
        return
    im=Image.new('RGB',(1200,630),'#f7f9f8');draw=ImageDraw.Draw(im)
    sans=lambda size:ImageFont.truetype(str(FONTS/'type-0.ttf'),size)
    serif=lambda size:ImageFont.truetype(str(FONTS/'type-6.ttf'),size)
    italic=lambda size:ImageFont.truetype(str(FONTS/'type-4.ttf'),size)
    draw.text((65,52),'LongChang.',font=sans(26),fill=INK)
    draw.text((65,142),'A world to explore.',font=serif(57),fill=INK)
    draw.text((65,210),'Laws to discover.',font=italic(60),fill=TEAL)
    draw.text((65,325),'Can LLMs Uncover Hidden Physical Laws',font=sans(18),fill=MUTED)
    draw.text((65,357),'through Free Exploration?',font=sans(18),fill=MUTED)
    draw.text((65,425),'15 worlds  ·  12 language models',font=sans(18),fill=INK)
    draw.text((65,550),'Anonymous research project',font=sans(15),fill=MUTED)
    art=Image.open(SITE/'assets/images/glass-world.webp').convert('RGBA');art.thumbnail((560,535))
    im.paste(art,(632,49),art)
    draw.line((65,513,1135,513),fill='#dbe4e3',width=1)
    im.save(SITE/'assets/images/social-card.png',optimize=True)
    print('Exported three figures in SVG and PNG, plus the sharing card.')


if __name__=='__main__':main()
