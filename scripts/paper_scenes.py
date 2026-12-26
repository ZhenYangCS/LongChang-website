from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def paper_scene_names():
    path = ROOT / 'ICML/tables/scene_overview.tex'
    text = re.sub(r'(?<!\\)%[^\n]*', '', path.read_text())
    pairs = re.findall(r'\\scenecaptionedcard\{(\d{2})\}\{([^}]+)\}', text)
    names = dict(pairs)
    assert len(pairs) == 15 and set(names) == {f'{i:02}' for i in range(1, 16)}
    return names, path


def paper_scene_laws():
    names,_=paper_scene_names()
    path=ROOT/'ICML/secs/08_appendix.tex'
    text=path.read_text()
    rows=re.findall(r'^\s*(\d{2}) ([^&\n]+) & (.*?)\\\\\s*$',text,re.M)
    laws={}
    for number,name,law in rows:
        if number not in names:continue
        assert name.strip()==names[number],f'Appendix/overview name mismatch for {number}'
        law=law.replace('$','').replace('~',' ')
        law=law.replace(r'App. \ref{apx:scenes}','see the scene appendix')
        law=re.sub(r'\\sqrt\{([^}]+)\}',r'√(\1)',law)
        law=re.sub(r'\\(?:mathbf|mathrm|texttt)\{([^}]+)\}',r'\1',law)
        law=re.sub(r'\\(?:mathbf|mathrm|texttt)\s*','',law)
        for command,replacement in [(r'\geq','≥'),(r'\leq','≤'),(r'\pi','π'),(r'\sin','sin'),(r'\max','max')]:
            law=law.replace(command,replacement)
        law=re.sub(r'_\{([^}]+)\}',r'_\1',law)
        law=re.sub(r'\^\{([^}]+)\}',r'^\1',law)
        laws[number]=' '.join(law.split())
    assert set(laws)==set(names),'All 15 appendix laws are required'
    return laws,path
