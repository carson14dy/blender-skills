import bpy
bpy.ops.wm.open_mainfile(filepath='SCRATCH/bundle/rj-3d1c6f/model_site.blend')
bad=('42nd','missoula','2238','rooftec','46.82','114.03','/tmp','/home','scratch','montana')
hits=[]
for coll in ('objects','meshes','materials','images','collections','scenes','worlds','cameras','lights','curves','texts','libraries','node_groups','fonts'):
    for idb in getattr(bpy.data,coll):
        s=[idb.name]+[str(getattr(idb,a,'')) for a in ('filepath','filepath_raw')]+[str(k)+'='+str(v) for k,v in idb.items()]
        for t in s:
            if any(b in t.lower() for b in bad): hits.append((coll,t[:120]))
print('identifying strings in datablock names/paths/props:',hits or 'none')
print('images',[(i.name,i.filepath,i.packed_file is not None,tuple(i.size)) for i in bpy.data.images])
print('filepath stored',repr(bpy.data.filepath[-40:]))
