import bpy, sys, os, math
out = sys.argv[sys.argv.index("--")+1]
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene
def cam(sc, loc, rot):
    c = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(c); c.location = loc; c.rotation_euler = rot; sc.camera = c
def sun(sc):
    l = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); l.data.energy = 3; l.rotation_euler = (0.7, 0.2, 0.6); sc.collection.objects.link(l)
# exterior: a house box with a gable roof on a ground plane, camera outside
sc = reset(); w = bpy.data.worlds.new("W"); sc.world = w
bpy.ops.mesh.primitive_plane_add(size=80); bpy.ops.mesh.primitive_cube_add(size=1, location=(0,0,1.5)); bpy.context.object.scale=(10,7,3)
bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=7.5, depth=2.5, location=(0,0,4.25)); bpy.context.object.rotation_euler=(0,0,math.radians(45)); bpy.context.object.scale=(1.4,1,1)
sun(sc); cam(sc, (22,-22,9), (math.radians(72),0,math.radians(45)))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,"exterior.blend"))
# interior: camera inside a closed room
sc = reset(); bpy.ops.mesh.primitive_cube_add(size=1, location=(0,0,1.5)); bpy.context.object.scale=(8,6,3)
bpy.ops.object.modifier_add(type="SOLIDIFY")
l = bpy.data.objects.new("Lamp", bpy.data.lights.new("Lamp","POINT")); l.location=(0,0,2.5); l.data.energy=300; sc.collection.objects.link(l)
cam(sc, (0,-2,1.6), (math.radians(90),0,0))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,"interior.blend"))
# caustics: exterior + shadow-caustic caster/receiver
sc = reset(); bpy.ops.mesh.primitive_plane_add(size=20); bpy.context.object.cycles.is_caustics_receiver=True
bpy.ops.mesh.primitive_uv_sphere_add(location=(0,0,1)); bpy.context.object.cycles.is_caustics_caster=True
sun(sc); sc.objects["Sun"].data.cycles.is_caustics_light=True; cam(sc,(8,-8,5),(math.radians(65),0,math.radians(45)))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,"caustics.blend"))
