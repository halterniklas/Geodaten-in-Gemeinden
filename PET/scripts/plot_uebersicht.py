"""Uebersichtskarte der PET-Kantonslayer (K001-Klassen, 100 m, Modus)."""
import glob, sys, os, numpy as np, rasterio, pyogrio, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
sys.path.insert(0, os.path.dirname(__file__)); from pet_metadaten import K001
res=100; x0,y0,x1,y1=2480000,1070000,2840000,1300000
W,H=(x1-x0)//res,(y1-y0)//res; can=np.zeros((H,W),np.uint8)
files=sorted(glob.glob('raster/pet_k001_*.tif'), key=lambda f: 'sh' in f)  # SH (Rohdaten mit Umland) zuletzt
for f in files:
    r=rasterio.open(f); d=np.zeros((H,W),np.uint8)
    reproject(r.read(1),d,src_transform=r.transform,src_crs=r.crs,dst_transform=from_origin(x0,y1,res,res),dst_crs=r.crs,src_nodata=0,dst_nodata=0,resampling=Resampling.mode)
    m=(can==0)&(d>0); can[m]=d[m]
cols=[(1,1,1,0)]+[tuple(c/255 for c in k[2]) for k in K001]
st=pyogrio.read_dataframe('PET_Schweiz.gdb',layer='PET_Kantone_Status')
fig,ax=plt.subplots(figsize=(14,9.5),dpi=150)
colmap={'in GDB':'#ffffff','vorhanden, nicht in GDB':'#c9d7e8','nur PDF':'#e8e1c9'}
st.plot(ax=ax,color=[colmap.get(s,'#eeeeee') for s in st.pet_status],edgecolor='#444',linewidth=0.6)
ax.imshow(np.ma.masked_equal(can,0),extent=(x0,x1,y0,y1),cmap=ListedColormap(cols),vmin=0,vmax=16,interpolation='nearest',zorder=2)
st.boundary.plot(ax=ax,color='#333',linewidth=0.6,zorder=3)
for _,r in st.iterrows():
    p=r.geometry.representative_point(); ax.text(p.x,p.y,r.kt,fontsize=8,ha='center',va='center',zorder=4,color='#111',fontweight='bold')
h=[Patch(color=cols[i+1],label=k[0]+' °C') for i,k in enumerate(K001)]
h+=[Patch(facecolor='#c9d7e8',edgecolor='#444',label='PET vorhanden, nicht in GDB'),Patch(facecolor='#e8e1c9',edgecolor='#444',label='nur PDF'),Patch(facecolor='#eeeeee',edgecolor='#444',label='in Erarbeitung / keine')]
ax.legend(handles=h,loc='lower left',fontsize=7,ncol=2,title='PET 14 Uhr (K001-Klassen)',title_fontsize=8)
ax.set_xlim(x0,x1); ax.set_ylim(y0,y1); ax.set_axis_off()
ax.set_title('PET_Schweiz.gdb – kantonale PET-Layer (je Kanton eigene Methode, nicht zusammengeführt)',fontsize=11)
plt.tight_layout(); plt.savefig('uebersicht_pet_kantone.png')
