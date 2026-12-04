import sys, time
sys.path.insert(0, ".")
from kaynaklar import kayit
k = kayit.al("mangtto")
print("kaynak:", k.ad)
t=time.time(); ar = k.ara("one punch"); print("ara", len(ar), f"{time.time()-t:.1f}s", ar[0].ad if ar else None)
t=time.time(); bl = k.bolumler("one-punch-man"); print("bolumler", len(bl), f"{time.time()-t:.1f}s", bl[0].no if bl else None, bl[-1].no if bl else None)
t=time.time(); s = k.seri("one-punch-man"); print("seri", s.ad, s.kapak[:60], f"{time.time()-t:.1f}s")
t=time.time(); sf = k.sayfalar("one-punch-man", 244); print("sayfalar", len(sf), f"{time.time()-t:.1f}s", sf[0][:70])
t=time.time(); a = k.ana_sayfa(); print("ana", [r["baslik"] for r in a["raflar"]][:5], len(a["one_cikan"]), f"{time.time()-t:.1f}s")
t=time.time(); l = k.listeler(); print("listeler", len(l), l[0]["ad"] if l else None, f"{time.time()-t:.1f}s")
