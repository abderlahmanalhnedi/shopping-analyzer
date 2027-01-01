"""Spending, price and shopping-rhythm analysis of the stored receipts (prints a summary)."""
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
C=[("Baby & Kind","pampers|windel|höschen|aptamil|hipp|lupilu|baby(?!.*(banan|spinat))|feucht|quetsch|maisstang|spiel|puzzle|schnee|kinder(?!tuch)(?! rieg| buen| scho)|maxi|brei|bebe|blutdruck"),
("Haushalt & Drogerie","toilet|küchent|taschent|tempo |always|lenor|perwoll|coral|somat|müllb|abfall|alufol|aluminiu|head|h&s|pantene|colgate|dove|nivea|rexona|drano|sagrotan|wäsche|toipa|dusch|shamp|deo|seife|spül|reinig|zahn|wc|bade|repair|w5|folie|binde|slip|creme soft|men exp|fairy|schwamm|waschm|weichsp|persil|ariel|backpap|tüte|gilette|gillette|rasier|cien|formil|frosch|finish|entkalk|haar|batter"),
("Blumen & Non-Food","strauß|strauss|chrysan|blumenst|gießkan|rosen|tulp|orchid|pflanz|kerze|socken|shirt|hose|leggin|matte|lampe|led|pfanne|topf|set-|-0[0-9]{6}|zeitung|karte|geschenk|livarno|parkside|silvercr|esmara|box$"),
("Fleisch & Fisch","hähn|häh\\.|chicken|rind|hack|hambur|cevap|lachs|thunf|fisch|seelachs|pute|steak|wurst|salami|garnel|forelle|nugget|crispies|lamm|kalb|döner|sucuk|msc|hering|makrel|kebab"),
("Eier & Milchprodukte","eier|milch(?!schok)|butter(?!kek)(?! chick)|käse|mozz|gouda|cheddar|emment|parmig|burrata|joghurt|jogh|quark|skyr|sahne|rama|creme zum|camemb|exquisa|feta|hirten|ayran|kefir|frisch?käse|halloumi|grana|schmand|philad|monte|pudding|mascar|ricotta|crème|creme f"),
("Getränke","cola|fanta|sprite|red bull|saft|nektar|capri|drink|wasser(?!mel)|getränk|granini|nescaf|kaffee|tee\\b|eistee|mezzo|schorle|limo|sirup|energy|7up|pepsi|volvic|espresso|cappu|monster|smooth"),
("Obst & Gemüse","tomat|gurk|paprika(?!.*(chips|crus))|aubergin|radies|petersil|champig|romana|salat|erdbeer|bohnen|zitron|minze|melon|kartoffel|knobl|kirsch|granat|spinat(?!.*pizza)|peperoni|banan|avocado|lauch|zucchin|zwieb|apfel|äpfel|orange|heidel|blumenk|brocc|quitt|aprikos|nektar|traub|zwetsch|feige|möhr|rucola|mais(?!st)|dill|koriand|birne|mango|kiwi|ananas|pfirs|pflaum|himbeer|brombeer|johannis|mandarin|clement|ingwer|sellerie|kohl|rettich|porree|okra|schnittl|basil|grapef|pomel|kräuter|kürbis|süßkart|fenchel|limett|erbsen|karott|litschi|papaya|maracuja|physal|rote bete|salbei|thymian|rosmar|kaki|dattel(?!.*medj)|bauern"),
("Snacks & Süßes","chips|crusp|erdnuss|schoko|schok|milka|kinder|raffael|ferrero|oreo|eis\\b|stieleis|plombir|langnese|twister|torte|kuchen|keks|waffel|macaron|wrigley|lay|mandeln|cashew|snack|pistaz|nuss|nüss|honigk|gummi|haribo|bonbon|cookie|muffin|donut|croiss|berliner|dattel|cranb|rosin|popcorn|studenten|funny|bugles|dubai|toffif|snick|mars|twix|bueno|lolly|riegel|funny|pringle|magnum|kern|eiscr|brown|biscu"),
("Brot, Vorrat & Fertiges","")]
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
yr=R.groupby(R.d.dt.year).agg(t=("tot","sum"),n=("tot","size"),l=("lp","sum"),r=("reg","sum"),s=("st","sum"))
print("YR",[(int(k),round(a.t),int(a.n),round(a.l),round(a.r),round(a.s,1)) for k,a in yr.iterrows()])
print("CAT",P.pivot_table(index="c",columns="y",values="v",aggfunc="sum").fillna(0).round(0).astype(int).to_csv(sep=";").replace("\n","|"))
V=P[P.c=="Brot, Vorrat & Fertiges"].groupby("n").v.sum().sort_values(ascending=False)
print("REST",";".join(f"{k}:{v:.0f}" for k,v in V.head(170).items()))
for c in ["Baby & Kind","Blumen & Non-Food","Getränke","Snacks & Süßes","Haushalt & Drogerie","Eier & Milchprodukte","Fleisch & Fisch"]:
    V=P[P.c==c].groupby("n").v.sum().sort_values(ascending=False);print("#",c,len(V),";".join(f"{k}:{v:.0f}" for k,v in V.head(55).items()))
