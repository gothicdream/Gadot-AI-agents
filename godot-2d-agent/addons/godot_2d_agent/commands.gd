@tool
extends RefCounted
## Command handlers. Each `cmd_<name>(params: Dictionary) -> Dictionary`.
## Return {"error": "..."} on failure, otherwise any JSON-friendly dictionary.
## Requires Godot 4.3+ (EditorInterface singleton, TileMapLayer).

var plugin: EditorPlugin


func _init(p: EditorPlugin) -> void:
	plugin = p


# ------------------------------------------------------------------ helpers

func _root() -> Node:
	return EditorInterface.get_edited_scene_root()


func _node(path: String) -> Node:
	var r := _root()
	if r == null:
		return null
	if path == "" or path == ".":
		return r
	return r.get_node_or_null(NodePath(path))


func _err(msg: String) -> Dictionary:
	return {"error": msg}


func _no_scene() -> Dictionary:
	return _err("No scene is open in the editor. Call create_scene or open_scene first.")


func _is_node_type(t: String) -> bool:
	return ClassDB.class_exists(t) and (t == "Node" or ClassDB.is_parent_class(t, "Node")) and ClassDB.can_instantiate(t)


func _v2(a) -> Vector2:
	if a is Array and a.size() >= 2:
		return Vector2(float(a[0]), float(a[1]))
	return Vector2.ZERO


## Convert JSON-friendly values into the type the property expects.
func _prep(obj: Object, prop: String, v):
	var cur = obj.get(prop)
	if v is String:
		var s: String = v
		if cur is Color and not s.begins_with("Color("):
			return Color(s)
		for prefix in ["Vector2(", "Vector2i(", "Color(", "Rect2(", "Rect2i(", "Transform2D(", "PackedVector2Array("]:
			if s.begins_with(prefix):
				return str_to_var(s)
		if s.begins_with("res://") and ResourceLoader.exists(s) and not (cur is String):
			return load(s)
	elif v is Array:
		if cur is Vector2 and v.size() == 2:
			return Vector2(float(v[0]), float(v[1]))
		if cur is Vector2i and v.size() == 2:
			return Vector2i(int(v[0]), int(v[1]))
		if cur is Color and v.size() >= 3:
			var a := float(v[3]) if v.size() > 3 else 1.0
			return Color(float(v[0]), float(v[1]), float(v[2]), a)
	elif v is float:
		if cur is int:
			return int(v)
	return v


func _ser(v) -> String:
	if v is Resource:
		return "%s(%s)" % [v.get_class(), v.resource_path]
	if v is Node:
		return "Node(%s)" % v.name
	if v is Object:
		return "Object(%s)" % v.get_class()
	return var_to_str(v)


func _walk(n: Node, root: Node) -> Dictionary:
	var d := {"name": str(n.name), "type": n.get_class(), "path": str(root.get_path_to(n))}
	var s = n.get_script()
	if s != null:
		d["script"] = s.resource_path
	var kids := []
	for c in n.get_children():
		kids.append(_walk(c, root))
	if kids.size() > 0:
		d["children"] = kids
	return d


# ----------------------------------------------------------------- commands

func cmd_ping(_p: Dictionary) -> Dictionary:
	var r := _root()
	return {
		"godot": Engine.get_version_info().get("string", "?"),
		"open_scene": r.scene_file_path if r != null else "",
	}


func cmd_get_scene_tree(_p: Dictionary) -> Dictionary:
	var r := _root()
	if r == null:
		return _no_scene()
	return {"scene_file": r.scene_file_path, "tree": _walk(r, r)}


func cmd_create_scene(p: Dictionary) -> Dictionary:
	var path: String = str(p.get("path", ""))
	var type: String = str(p.get("root_type", "Node2D"))
	var root_name: String = str(p.get("root_name", "Root"))
	if not path.begins_with("res://") or not path.ends_with(".tscn"):
		return _err("path must look like res://scenes/name.tscn")
	if not _is_node_type(type):
		return _err("Unknown or non-instantiable node type: %s" % type)
	var node: Node = ClassDB.instantiate(type)
	node.name = root_name
	var packed := PackedScene.new()
	packed.pack(node)
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	var e := ResourceSaver.save(packed, path)
	node.free()
	if e != OK:
		return _err("Could not save scene: %s" % error_string(e))
	EditorInterface.get_resource_filesystem().scan()
	EditorInterface.open_scene_from_path(path)
	return {"path": path, "root_type": type}


func cmd_open_scene(p: Dictionary) -> Dictionary:
	var path: String = str(p.get("path", ""))
	if not ResourceLoader.exists(path):
		return _err("Scene not found: %s" % path)
	EditorInterface.open_scene_from_path(path)
	return {"path": path}


func cmd_save_scene(_p: Dictionary) -> Dictionary:
	if _root() == null:
		return _no_scene()
	var e := EditorInterface.save_scene()
	if e != OK:
		return _err("Save failed: %s" % error_string(e))
	return {"saved": _root().scene_file_path}


func cmd_rescan(_p: Dictionary) -> Dictionary:
	EditorInterface.get_resource_filesystem().scan()
	return {"scanning": true}


func cmd_add_node(p: Dictionary) -> Dictionary:
	var root := _root()
	if root == null:
		return _no_scene()
	var parent_path := str(p.get("parent", "."))
	var parent := _node(parent_path)
	if parent == null:
		return _err("Parent node not found: '%s'. Use get_scene_tree to see valid paths." % parent_path)
	var type: String = str(p.get("type", "Node"))
	if not _is_node_type(type):
		return _err("Unknown or non-instantiable node type: %s" % type)
	var node: Node = ClassDB.instantiate(type)
	node.name = str(p.get("name", type))
	var props: Dictionary = p.get("properties", {})
	for k in props:
		var key := str(k)
		if not (key in node):
			node.free()
			return _err("%s has no property '%s'" % [type, key])
		node.set(key, _prep(node, key, props[k]))
	var ur := plugin.get_undo_redo()
	ur.create_action("MCP: add %s" % node.name, UndoRedo.MERGE_DISABLE, root)
	ur.add_do_method(parent, "add_child", node, true)
	ur.add_do_method(node, "set_owner", root)
	ur.add_do_reference(node)
	ur.add_undo_method(parent, "remove_child", node)
	ur.commit_action()
	return {"path": str(root.get_path_to(node)), "type": type}


func cmd_delete_node(p: Dictionary) -> Dictionary:
	var root := _root()
	if root == null:
		return _no_scene()
	var node := _node(str(p.get("node", "")))
	if node == null:
		return _err("Node not found: %s" % p.get("node", ""))
	if node == root:
		return _err("Cannot delete the scene root.")
	var parent := node.get_parent()
	var ur := plugin.get_undo_redo()
	ur.create_action("MCP: delete %s" % node.name, UndoRedo.MERGE_DISABLE, root)
	ur.add_do_method(parent, "remove_child", node)
	ur.add_undo_method(parent, "add_child", node, true)
	ur.add_undo_method(node, "set_owner", root)
	ur.add_undo_reference(node)
	ur.commit_action()
	return {"deleted": str(p.get("node", ""))}


func cmd_set_property(p: Dictionary) -> Dictionary:
	if _root() == null:
		return _no_scene()
	var node := _node(str(p.get("node", ".")))
	if node == null:
		return _err("Node not found: %s" % p.get("node", "."))
	var prop := str(p.get("property", ""))
	if not (prop in node):
		return _err("%s has no property '%s'. Use get_node_properties to list them." % [node.get_class(), prop])
	var old = node.get(prop)
	var val = _prep(node, prop, p.get("value"))
	var ur := plugin.get_undo_redo()
	ur.create_action("MCP: set %s" % prop, UndoRedo.MERGE_DISABLE, _root())
	ur.add_do_property(node, prop, val)
	ur.add_undo_property(node, prop, old)
	ur.commit_action()
	return {"node": str(p.get("node", ".")), "property": prop, "value": _ser(node.get(prop))}


func cmd_get_node_properties(p: Dictionary) -> Dictionary:
	if _root() == null:
		return _no_scene()
	var node := _node(str(p.get("node", ".")))
	if node == null:
		return _err("Node not found: %s" % p.get("node", "."))
	var filter := str(p.get("filter", "")).to_lower()
	var out := {}
	for info in node.get_property_list():
		var pname: String = info["name"]
		if (int(info["usage"]) & PROPERTY_USAGE_EDITOR) == 0 or pname == "":
			continue
		if filter != "" and not pname.to_lower().contains(filter):
			continue
		out[pname] = _ser(node.get(pname))
	return {"type": node.get_class(), "properties": out}


func cmd_attach_script(p: Dictionary) -> Dictionary:
	if _root() == null:
		return _no_scene()
	var node := _node(str(p.get("node", ".")))
	if node == null:
		return _err("Node not found: %s" % p.get("node", "."))
	var spath := str(p.get("script", ""))
	var script = load(spath) if ResourceLoader.exists(spath) else null
	if not (script is Script):
		return _err("Script not found or not a script: %s" % spath)
	var ur := plugin.get_undo_redo()
	ur.create_action("MCP: attach script", UndoRedo.MERGE_DISABLE, _root())
	ur.add_do_property(node, "script", script)
	ur.add_undo_property(node, "script", node.get_script())
	ur.commit_action()
	return {"node": str(p.get("node", ".")), "script": spath}


# -------------------------------------------------------------- 2D helpers

func cmd_add_collision_shape(p: Dictionary) -> Dictionary:
	var parent := _node(str(p.get("parent", ".")))
	if parent == null:
		return _err("Parent node not found: %s" % p.get("parent", "."))
	if not (parent is CollisionObject2D):
		return _err("Parent must be a CollisionObject2D (CharacterBody2D, Area2D, StaticBody2D, RigidBody2D). Got %s" % parent.get_class())
	var size := _v2(p.get("size", [16, 16]))
	var shape: Shape2D
	match str(p.get("shape", "rectangle")):
		"rectangle":
			var r := RectangleShape2D.new()
			r.size = size
			shape = r
		"circle":
			var c := CircleShape2D.new()
			c.radius = size.x / 2.0
			shape = c
		"capsule":
			var cap := CapsuleShape2D.new()
			cap.radius = size.x / 2.0
			cap.height = size.y
			shape = cap
		_:
			return _err("shape must be rectangle, circle or capsule")
	return cmd_add_node({
		"parent": p.get("parent", "."),
		"type": "CollisionShape2D",
		"name": p.get("name", "CollisionShape2D"),
		"properties": {"shape": shape, "position": p.get("offset", [0, 0])},
	})


func cmd_setup_animated_sprite(p: Dictionary) -> Dictionary:
	var tex := load(str(p.get("texture", ""))) as Texture2D
	if tex == null:
		return _err("Texture not found: %s" % p.get("texture", ""))
	var fw := int(p.get("frame_width", 16))
	var fh := int(p.get("frame_height", 16))
	if fw <= 0 or fh <= 0:
		return _err("frame_width and frame_height must be > 0")
	var cols := maxi(1, int(tex.get_width() / fw))
	var anims: Dictionary = p.get("animations", {})
	if anims.is_empty():
		return _err("animations is empty. Example: {\"idle\": {\"frames\": [0,1], \"fps\": 4, \"loop\": true}}")
	var frames := SpriteFrames.new()
	if frames.has_animation("default"):
		frames.remove_animation("default")
	var first := ""
	for anim_name in anims:
		var a: Dictionary = anims[anim_name]
		var n := str(anim_name)
		if first == "":
			first = n
		frames.add_animation(n)
		frames.set_animation_speed(n, float(a.get("fps", 8)))
		frames.set_animation_loop(n, bool(a.get("loop", true)))
		for idx in a.get("frames", []):
			var i := int(idx)
			var at := AtlasTexture.new()
			at.atlas = tex
			at.region = Rect2((i % cols) * fw, int(i / cols) * fh, fw, fh)
			frames.add_frame(n, at)
	return cmd_add_node({
		"parent": p.get("parent", "."),
		"type": "AnimatedSprite2D",
		"name": p.get("name", "AnimatedSprite2D"),
		"properties": {"sprite_frames": frames, "animation": first, "autoplay": first},
	})


func cmd_create_tileset(p: Dictionary) -> Dictionary:
	var path := str(p.get("path", ""))
	if not path.begins_with("res://") or not path.ends_with(".tres"):
		return _err("path must look like res://tiles/world.tres")
	var tex := load(str(p.get("texture", ""))) as Texture2D
	if tex == null:
		return _err("Texture not found: %s" % p.get("texture", ""))
	var s := int(p.get("tile_size", 16))
	if s <= 0:
		return _err("tile_size must be > 0")
	var solid := bool(p.get("solid", false))
	var ts := TileSet.new()
	ts.tile_size = Vector2i(s, s)
	if solid:
		ts.add_physics_layer()
	var src := TileSetAtlasSource.new()
	src.texture = tex
	src.texture_region_size = Vector2i(s, s)
	ts.add_source(src)
	var cols := int(tex.get_width() / s)
	var rows := int(tex.get_height() / s)
	var h := s / 2.0
	var pts := PackedVector2Array([Vector2(-h, -h), Vector2(h, -h), Vector2(h, h), Vector2(-h, h)])
	for y in rows:
		for x in cols:
			var c := Vector2i(x, y)
			src.create_tile(c)
			if solid:
				var td := src.get_tile_data(c, 0)
				td.add_collision_polygon(0)
				td.set_collision_polygon_points(0, 0, pts)
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	var e := ResourceSaver.save(ts, path)
	if e != OK:
		return _err("Could not save tileset: %s" % error_string(e))
	EditorInterface.get_resource_filesystem().scan()
	return {"path": path, "tiles": cols * rows, "columns": cols, "rows": rows, "solid": solid}


func cmd_tilemap_set_cells(p: Dictionary) -> Dictionary:
	var node := _node(str(p.get("layer", "")))
	if node == null:
		return _err("Layer node not found: %s" % p.get("layer", ""))
	if not (node is TileMapLayer):
		return _err("Node is %s but a TileMapLayer is required (Godot 4.3+)." % node.get_class())
	var layer := node as TileMapLayer
	if layer.tile_set == null:
		return _err("Layer has no tile_set. Use set_property with property 'tile_set' and a res://...tres path.")
	var n := 0
	for c in p.get("cells", []):
		if c is Array and c.size() >= 5:
			var coords := Vector2i(int(c[0]), int(c[1]))
			if int(c[2]) < 0:
				layer.erase_cell(coords)
			else:
				layer.set_cell(coords, int(c[2]), Vector2i(int(c[3]), int(c[4])))
			n += 1
	return {"cells_written": n, "note": "Call save_scene to persist."}


# ------------------------------------------------------------ project-level

func cmd_add_input_action(p: Dictionary) -> Dictionary:
	var action := str(p.get("action", ""))
	if action == "":
		return _err("action is required")
	var events := []
	for k in p.get("keys", []):
		var code := OS.find_keycode_from_string(str(k))
		if code == KEY_NONE:
			return _err("Unknown key name: %s (examples: A, Left, Space, Shift, Enter)" % k)
		var ev := InputEventKey.new()
		ev.physical_keycode = code
		events.append(ev)
	ProjectSettings.set_setting("input/" + action, {"deadzone": 0.5, "events": events})
	var e := ProjectSettings.save()
	if e != OK:
		return _err("Could not save project settings: %s" % error_string(e))
	return {"action": action, "keys": p.get("keys", [])}


func cmd_add_autoload(p: Dictionary) -> Dictionary:
	var aname := str(p.get("name", ""))
	var path := str(p.get("path", ""))
	if aname == "" or not ResourceLoader.exists(path):
		return _err("name is required and path must exist")
	ProjectSettings.set_setting("autoload/" + aname, "*" + path)
	var e := ProjectSettings.save()
	if e != OK:
		return _err("Could not save project settings: %s" % error_string(e))
	return {"autoload": aname, "path": path, "note": "Reload the project to see it in the Autoload tab."}


# ------------------------------------------------------------- run / observe

func cmd_play(p: Dictionary) -> Dictionary:
	var which := str(p.get("which", "main"))
	match which:
		"main":
			EditorInterface.play_main_scene()
		"current":
			EditorInterface.play_current_scene()
		_:
			if not ResourceLoader.exists(which):
				return _err("Scene not found: %s" % which)
			EditorInterface.play_custom_scene(which)
	return {"playing": which}


func cmd_stop(_p: Dictionary) -> Dictionary:
	EditorInterface.stop_playing_scene()
	return {"playing": false}


func cmd_screenshot_editor(_p: Dictionary) -> Dictionary:
	EditorInterface.set_main_screen_editor("2D")
	var vp := EditorInterface.get_editor_viewport_2d()
	var img := vp.get_texture().get_image()
	if img == null:
		return _err("Could not read the 2D viewport.")
	return {
		"png_base64": Marshalls.raw_to_base64(img.save_png_to_buffer()),
		"width": img.get_width(),
		"height": img.get_height(),
	}
