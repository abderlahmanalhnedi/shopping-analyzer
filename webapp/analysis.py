"""Spending, price and shopping-rhythm analysis of the stored receipts (prints JSON)."""
import json
import pandas as pd
def f(v):
    try:return float(str(v).replace(",",".")) if v not in(None,"") else 0.
    except ValueError:return 0.
R=[];I=[]
for r in json.load(open("/opt/shopping-analyzer/lidl_receipts.json")):
    d=pd.to_datetime(r["purchase_date"][:10],format="%Y.%m.%d")
    st=f(r.get("sticker_discount_amount"))
    R.append(dict(d=d,t=r.get("purchase_time"),tot=f(r.get("total_price")),lp=f(r.get("lidlplus_saved_amount")),reg=f(r.get("saved_amount"))-st,st=st,pf=f(r.get("saved_pfand")),n=len(r["items"]),s=r.get("store")))
    for x in r["items"]:
        q=f(x.get("quantity")) or 1.;p=f(x["price"]);v=q*p
        if q<0 or p<0:v=-abs(v)
        I.append(dict(d=d,n=x["name"],q=q,p=p,v=v,u=x.get("unit")))
R=pd.DataFrame(R).sort_values("d");I=pd.DataFrame(I).sort_values("d")
import re,numpy as np
I=I.reset_index(drop=True);R=R.reset_index(drop=True);I["y"]=I.d.dt.year;I["pf"]=I.n.str.contains("pfand",case=False)
T=pd.Timestamp("2026-12-31")
PROD="Obst & Gemüse";REST="Brot, Vorrat & Sonstiges"
C=[("Snacks & Süßes","kinder (cards|duo|bueno|riegel|schok)|loacker|dubai|kitkat|balisto|pick up|ben&jer|mövenp|schöller|mondelez|nougat|panettone|knusper.?schok|knusper dark|extra citrus|sour straw|look-o|zimtschn|nutella"),
("Baby & Kind","pampers|windel|wind\\.comf|aptamil|hipp|lupilu|babyf|bio baby|quetsch|maisstang|spielz|spiel b|puzzle|schnee(ov|st)|kinderzahn|flugspiel"),
("Haushalt & Drogerie","toilet|küchent|taschent|tempo |always|lenor|perwoll|coral|somat|müllb|abfall|aluminiu|head|h&s|pantene|colgate|dove|nivea|rexona|drano|sagrotan|wäsche|toipa|dusch|repair|wc |bade|folie|taft|axe |geschirr|kosmetik|universalt|odol|toppits|meister prop|beckmann|viss|fenstert|gesichts|aktiv gel|knotenb|allzweck|topfrein|scheibenw|cockpit|jumbo neo|sports balm|mignon|tragetasche|papiertr|men exp|duftk"),
("Blumen & Non-Food","strauß|chrysan|gießkan|blühpf|gypsoph|germini|vitamin|-0[0-9]{6}"),
(REST,"pesto|müsli|pizza|pfeffer|ketchup|mayonn|chips dip|dips|tortilla|toast|sandwich|hummus|guacam|döner|torte|schneck|käseschn|schmelz.*pom|rosenpap|salz$|jodsalz|chili|curry|gewürz|sonnenbl|oliven|rapsöl|barilla|fries|fritt|frites|pommes|pomm$|blätterteig|rührteig|pass\\w* tom|passierte|tomate frito|honig fl|blütenhon|backmisch|backkakao|kokosn|kokosr"),
("Fleisch & Fisch","hähn|häh\\.|chicken|rind|hackfl|hambur|cevap|lachs|thunf|fisch(?!e)|seelachs|pute|steak|wurst|salami|garnel|forelle|nugget|crispies|lamm|kebab|msc|cordon"),
("Eier & Milchprodukte","eier|milch|butter(?!kek)|käse|mozz|gouda|cheddar|emment|parmig|burrata|joghurt|jogh|quark|skyr|sahne|rama|creme zum|camemb|exquisa|feta|ayran|grana pad|philad|monte|pudd|mascar|ricotta|provol|creatine pi|prot.porr|buko|gerieben"),
("Getränke","\\bcola|coca|fanta|red ?bull|saft(?!or)|granini|capri|drink|nescaf|kaffee|getränk|mezzo|limo|smooth|volvic|mineralw|cappuc|hohes c|valensina|erfrisch|kamille"),
("Snacks & Süßes","chips|crusp|erdnuss|schok|milka|raffael|ferrero|oreo|eis\\b|plombir|langnese|twister|kuchen|keks|waffel|macaron|wrigley|lay|mandeln|cashew|snack|pistaz|medjoul|nuss|nüss|honigk|cranb|funny|bugles|hanuta|früchte rieg|almondy|muffin|prot.nut|trüffel|lorenz|straccia|pinienk|daim"),
(PROD,"tomat|gurk|paprika|aubergin|radies|petersil|champig|romana|salat|erdbeer|bohnen|brechb|zitron|minze|melon|wassermel|kartoff|frühkart|knobl|kirsch|granat|spinat|peperoni|banan|avocado|lauch|zucchin|zwieb|apfel|orange|heidel|blumenk|brocc|aprikos|nektar|traub|zwetsch|feige|möhr|rucola|mais|birne|mango|kiwi|ananas|pfirs|beere|mandarin|clement|ingwer|kohl|basil|kräut|topfk|kürbis|limett|erbsen|spargel|suppengr|mirabell|kaiserg|dill|koriand|saftor|dattel"),
(REST,"")]
def cat(n):
    l=n.lower()
    for c,r in C:
        if re.search(r,l):return c
I["c"]=I.n.map(cat);P=I[~I.pf].copy()
# Angebote wie im Dashboard
of=pd.Series(False,index=P.index);W=pd.Timedelta(days=120)
for _,g in P[P.p>0].groupby(["n","u"]):
    if len(g)<2:continue
    D=g.d.values;X=g.p.values
    for i,a,b in zip(g.index,D,X):
        m=[s.max() for s in(X[(D<a)&(D>=a-W)],X[(D>a)&(D<=a+W)]) if len(s)]
        if m and b<.9*min(m):of[i]=True
P["o"]=of

import json
J={};r2=lambda x:None if pd.isna(x) else round(float(x),2)
R["y"]=R.d.dt.year;n_=P.groupby("y").size()
J["yr"]=[[int(k),r2(a.tot.sum()),len(a),r2(a.lp.sum()),r2(a.reg.sum()+a.st.sum()),int(n_[k])] for k,a in R.groupby("y")]
J["mon"]=[[f"{k:%Y-%m}",r2(a.tot),int(a.n)] for k,a in R.set_index("d").resample("MS").agg({"tot":"sum","n":"size"}).iterrows()]
pt=P.pivot_table(index="c",columns="y",values="v",aggfunc="sum").fillna(0)
J["cat"]=[[k]+[int(round(x)) for x in a] for k,a in pt.iterrows()]
m=P[P.c=="Fleisch & Fisch"];J["meat"]=[[f"{k:%Y-%m}",int(round(v))] for k,v in m.set_index("d").v.resample("MS").sum().items() if v>0]
# Familien: Rhythmus
F={"Eier":("Eier & Milchprodukte","eier"),"Tomaten":(PROD,"tomat"),"Gurken":(PROD,"gurk"),"Paprika & Peperoni":(PROD,"paprika|peperoni"),"Auberginen":(PROD,"auberg"),"Radieschen":(PROD,"radies"),"Petersilie":(PROD,"petersil"),"Minze":(PROD,"minze"),"Champignons":(PROD,"champig"),"Salat":(PROD,"romana|salat"),"Grüne Bohnen":(PROD,"bohnen"),"Zitronen":(PROD,"zitron"),"Bananen":(PROD,"banan"),"Avocado":(PROD,"avocado"),"Kartoffeln":(PROD,"kartoff"),"Zwiebeln":(PROD,"zwieb"),"Knoblauch":(PROD,"knobl"),"Milch":("Eier & Milchprodukte","milch"),"Butter":("Eier & Milchprodukte","butter"),"Mozzarella":("Eier & Milchprodukte","mozz"),"Olivenöl":(REST,"oliven(ö|hoj)|natives oli"),"Hummus":(REST,"hummus"),"Toast & Sandwich":(REST,"toast|sandw"),"Toilettenpapier":("Haushalt & Drogerie","toilet|toipa"),"Küchentücher":("Haushalt & Drogerie","küchent"),"Taschentücher":("Haushalt & Drogerie","taschent|tempo"),"Hähnchen":("Fleisch & Fisch","hähn|häh"),"Windeln":("Baby & Kind","pampers|wind"),"Chips":("Snacks & Süßes","chips|lays|funny.*ges"),"Nüsse":("Snacks & Süßes","cashew|mandeln|pistaz")}
J["fam"]=[]
for f_,(c,rx) in F.items():
    g=P[(P.c==c)&P.n.str.contains(rx,case=False)];L=g[g.y==2026];D=sorted(set(L.d))
    gap=np.median(np.diff([x.toordinal() for x in D])) if len(D)>2 else None
    J["fam"].append([f_,int(round(g[g.y==2025].v.sum())),int(round(L.v.sum())),len(D),gap and float(gap),str(g.d.max())[:10]])
# Artikelpreise
J["art"]=[]
for (n,u),g in P[P.p>0].groupby(["n","u"]):
    if len(g)<7 or g.v.sum()<12:continue
    ok=g[~g.o];L=g[g.y==2026]
    if L.empty:continue
    b={y:r2(ok[ok.y==y].p.median()) for y in(2024,2025,2026)}
    J["art"].append([n,u,len(g),b[2024],b[2025],b[2026],r2(L.p.min()),int(L.o.sum()),len(L),r2(L.q.sum()),r2(L.v.sum())])
J["art"].sort(key=lambda x:-x[-1])
def idx(a,b,q):
    x=q[~q.o&(q.p>0)];A=x[x.y==a].groupby(["n","u"]).p.mean();B=x[x.y==b].groupby(["n","u"]).agg(p=("p","mean"),q=("q","sum"))
    B=B.join(A.rename("a"),how="inner");return [r2((B.p*B.q).sum()/(B.a*B.q).sum()*100-100),len(B),r2((B.p*B.q).sum())]
J["idx"]={"all2526":idx(2025,2026,P),"all2426":idx(2024,2026,P),"ohneOG2526":idx(2025,2026,P[P.c!=PROD]),"ohneOG2426":idx(2024,2026,P[P.c!=PROD]),"OG2526":idx(2025,2026,P[P.c==PROD])}
S=["Tomaten Strauch","Gurken","Paprika grün, scharf","Auberginen","Radieschen","K.champignons","Erdbeeren","Stangenbohnen","Zitronen 750g","Lauchzwiebeln","Petersilie","Mini Romana","Strauch Tomaten","Cherrystrauchtomaten"]
J["sea"]={}
for n in S:
    g=P[(P.n==n)&(P.y>=2024)].groupby(P.d.dt.month).p.agg(["mean","size"]);J["sea"][n]=[[int(k),r2(a["mean"]),int(a["size"])] for k,a in g.iterrows()]
L=R[R.y==2026];J["wd"]=[[int(k),len(a),r2(a.tot.sum())] for k,a in L.groupby(L.d.dt.weekday)]
J["size"]=[[str(k),len(a),r2(a.tot.sum())] for k,a in L.groupby(pd.cut(L.tot,[-1,15,40,80,999],labels=["<15","15-40","40-80",">80"]),observed=True)]
J["off"]=[[int(y),int(g.o.sum()),len(g),r2(g[g.o].v.sum()),r2(g.v.sum())] for y,g in P.groupby("y")]
J["top26"]=[[n,c,r2(v)] for (n,c),v in P[P.y==2026].groupby(["n","c"]).v.sum().sort_values(ascending=False).head(25).items()]
J["restnames"]=";".join(f"{k}:{v:.0f}" for k,v in P[P.c==REST].groupby("n").v.sum().sort_values(ascending=False).head(60).items())
J["prododd"]=";".join(k for k in sorted(set(P[P.c.isin([PROD,"Getränke","Fleisch & Fisch"])].n)) if not re.search("tomat|gurk|papr|auber|radie|peter|champ|salat|roman|erdb|bohn|zitr|minz|melo|karto|knobl|kirs|banan|avoc|lauch|zucch|zwieb|apfel|hähn|cola|fanta|thunf|lachs|rind|orang",k.lower()))
print(json.dumps(J,ensure_ascii=False,separators=(",",":"),default=float))
