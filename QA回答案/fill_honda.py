# NSR追加観点の表へ「Honda判断」「根拠」列を書き込む（xlsx内XML直接編集。画像等を壊さない）
# usage: python3 -I fill_honda.py <src_xlsx> <dst_xlsx> <plan.json>
# plan.json: {"sheets":[{"sheet":..,"hdr_row":2,"honda_col":"L"|null,"new_cols":["L","M"]|null,"evid_col":"M","rows":[{"row":3,"decision":..,"evidence":..}]}]}
import sys,zipfile,re,copy,json
from lxml import etree
src,dst,plan=sys.argv[1],sys.argv[2],json.load(open(sys.argv[3]))
NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'; RNS='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
q=lambda t:'{%s}%s'%(NS,t); XML='{http://www.w3.org/XML/1998/namespace}space'
zin=zipfile.ZipFile(src)
wbx=etree.fromstring(zin.read('xl/workbook.xml')); rels=etree.fromstring(zin.read('xl/_rels/workbook.xml.rels'))
rid2t={r.get('Id'):r.get('Target') for r in rels}
sheetfile={}
for s in wbx.find(q('sheets')):
    t=rid2t[s.get('{%s}id'%RNS)]; sheetfile[s.get('name')]=('xl/'+t) if not t.startswith('/') else t[1:]
styles=etree.fromstring(zin.read('xl/styles.xml')); cx=styles.find(q('cellXfs'))
cache={}
def wrapstyle(s):
    s=int(s or 0)
    if s in cache: return cache[s]
    xf=cx[s]; al=xf.find(q('alignment'))
    if al is not None and al.get('wrapText')=='1' and al.get('vertical')=='top': cache[s]=s; return s
    n=copy.deepcopy(xf); a=n.find(q('alignment'))
    if a is None:
        a=etree.SubElement(n,q('alignment')); pr=n.find(q('protection'))
        if pr is not None: n.remove(a); pr.addprevious(a)
    a.set('wrapText','1'); a.set('vertical','top'); n.set('applyAlignment','1')
    cx.append(n); cx.set('count',str(len(cx))); cache[s]=len(cx)-1; return cache[s]
def colnum(c):
    n=0
    for ch in c: n=n*26+ord(ch)-64
    return n
def getcell(row,ref,style_from=None,create=True):
    for c in row:
        if c.get('r')==ref: return c
    if not create: return None
    c=etree.Element(q('c')); c.set('r',ref)
    col=colnum(re.match(r'[A-Z]+',ref).group(0)); pos=0
    for i,cc in enumerate(row):
        if colnum(re.match(r'[A-Z]+',cc.get('r')).group(0))<col: pos=i+1
    row.insert(pos,c)
    if style_from: 
        for cc in row:
            if cc.get('r')==style_from: c.set('s',cc.get('s') or '0')
    return c
def setval(c,t,wrap=True):
    for ch in list(c): c.remove(ch)
    if 't' in c.attrib: del c.attrib['t']
    if wrap: c.set('s',str(wrapstyle(c.get('s'))))
    c.set('t','inlineStr'); i=etree.SubElement(c,q('is')); tt=etree.SubElement(i,q('t')); tt.text=t; tt.set(XML,'preserve')
out={}; log=[]
for sh in plan['sheets']:
    path=sheetfile[sh['sheet']]; root=etree.fromstring(out.get(path) or zin.read(path))
    sd=root.find(q('sheetData')); rows={int(r.get('r')):r for r in sd}
    hr=sh['hdr_row']; hc=sh.get('honda_col'); ec=sh.get('evid_col')
    if sh.get('new_cols'):
        hc,ec=sh['new_cols']; prev=sh['prev_col']
        h=rows[hr]
        for col,title in ((hc,sh.get('titles',('Honda判断','Honda判断の根拠'))[0]),(ec,sh.get('titles',('Honda判断','Honda判断の根拠'))[1])):
            c=getcell(h,f'{col}{hr}',style_from=f'{prev}{hr}'); setval(c,title,wrap=True)
    else:
        h=rows[hr]; c=getcell(h,f'{ec}{hr}',style_from=f'{hc}{hr}'); 
        if c.find(q('is')) is None and c.find(q('v')) is None: setval(c,'Honda判断の根拠')
    for it in sh['rows']:
        r=rows.get(it['row'])
        if r is None: log.append(('no row',sh['sheet'],it['row'])); continue
        style_ref=f"{sh.get('prev_col') or hc}{it['row']}"
        cell=getcell(r,f'{hc}{it["row"]}',style_from=style_ref)
        old=cell.find(q('is')) is not None or cell.find(q('v')) is not None
        if old and not sh.get('overwrite'): log.append(('skip-existing',sh['sheet'],it['row'])); continue
        setval(cell,it['decision'])
        if sh.get('only_decision'): log.append(('ok',sh['sheet'],it['row'])); continue
        e=getcell(r,f'{ec}{it["row"]}',style_from=style_ref); setval(e,it['evidence'])
        log.append(('ok',sh['sheet'],it['row']))
        if it.get('span',1)>1:
            mc=root.find(q('mergeCells'))
            if mc is None:
                mc=etree.Element(q('mergeCells')); sd.addnext(mc)
            for col in (hc,ec):
                m=etree.SubElement(mc,q('mergeCell')); m.set('ref',f"{col}{it['row']}:{col}{it['row']+it['span']-1}")
            mc.set('count',str(len(mc)))
    # dimension
    dm=root.find(q('dimension'))
    if dm is not None:
        m=re.match(r'([A-Z]+\d+):([A-Z]+)(\d+)',dm.get('ref') or '')
        if m and colnum(ec)>colnum(m.group(2)): dm.set('ref',f'{m.group(1)}:{ec}{m.group(3)}')
    # column width for new cols
    cols=root.find(q('cols'))
    for col in {hc,ec}:
        if cols is None:
            cols=etree.Element(q('cols')); root.find(q('sheetData')).addprevious(cols)
        n=colnum(col)
        if not any(int(cc.get('min'))<=n<=int(cc.get('max')) for cc in cols):
            cc=etree.SubElement(cols,q('col')); cc.set('min',str(n)); cc.set('max',str(n)); cc.set('width','16' if col==hc else '60'); cc.set('customWidth','1')
    out[path]=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
out['xl/styles.xml']=etree.tostring(styles,xml_declaration=True,encoding='UTF-8',standalone=True)
zo=zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED)
for it in zin.infolist(): zo.writestr(it,out.get(it.filename,zin.read(it.filename)))
zo.close()
import collections; print(collections.Counter(l[0] for l in log), [l for l in log if l[0]!='ok'][:5])
