@tool
extends EditorPlugin
## WebSocket bridge between the MCP server and the Godot editor.
## Listens on 127.0.0.1 only. Message format:
##   in : {"id": 1, "command": "get_scene_tree", "params": {...}}
##   out: {"id": 1, "ok": true, "result": {...}}  or  {"id": 1, "ok": false, "error": "..."}

const PORT := 6505
const Commands := preload("res://addons/godot_2d_agent/commands.gd")

var _tcp := TCPServer.new()
var _peers: Array[WebSocketPeer] = []
var _commands: RefCounted


func _enter_tree() -> void:
	_commands = Commands.new(self)
	var err := _tcp.listen(PORT, "127.0.0.1")
	if err != OK:
		push_error("Godot 2D Agent: cannot listen on port %d (%s)" % [PORT, error_string(err)])
	else:
		print("Godot 2D Agent: listening on 127.0.0.1:%d" % PORT)


func _exit_tree() -> void:
	for ws in _peers:
		ws.close()
	_peers.clear()
	_tcp.stop()


func _process(_delta: float) -> void:
	while _tcp.is_connection_available():
		var ws := WebSocketPeer.new()
		ws.inbound_buffer_size = 16 * 1024 * 1024
		ws.outbound_buffer_size = 16 * 1024 * 1024
		ws.accept_stream(_tcp.take_connection())
		_peers.append(ws)

	for ws in _peers.duplicate():
		ws.poll()
		match ws.get_ready_state():
			WebSocketPeer.STATE_OPEN:
				while ws.get_available_packet_count() > 0:
					var text: String = ws.get_packet().get_string_from_utf8()
					ws.send_text(JSON.stringify(_dispatch(JSON.parse_string(text))))
			WebSocketPeer.STATE_CLOSED:
				_peers.erase(ws)


func _dispatch(msg) -> Dictionary:
	if typeof(msg) != TYPE_DICTIONARY:
		return {"id": 0, "ok": false, "error": "Invalid JSON message"}
	var id = msg.get("id", 0)
	var cmd := "cmd_" + str(msg.get("command", ""))
	if not _commands.has_method(cmd):
		return {"id": id, "ok": false, "error": "Unknown command: %s" % msg.get("command", "")}
	var params = msg.get("params", {})
	if typeof(params) != TYPE_DICTIONARY:
		params = {}
	var res: Dictionary = _commands.call(cmd, params)
	if res.has("error"):
		return {"id": id, "ok": false, "error": res["error"]}
	return {"id": id, "ok": true, "result": res}
