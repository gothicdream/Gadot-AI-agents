@tool
extends EditorPlugin

# WHY: Use Godot's built-in TCPServer + WebSocketPeer so you need zero external Godot addons.
var _tcp_server := TCPServer.new()
var _peers: Array[WebSocketPeer] = []
const PORT := 6505


func _enter_tree() -> void:
	# WHY: Bind to 127.0.0.1 only so no other computer on your Wi-Fi can connect.
	var err := _tcp_server.listen(PORT, "127.0.0.1")
	if err == OK:
		print("[GodotPilot] Listening on ws://127.0.0.1:%d" % PORT)
	else:
		push_error("[GodotPilot] Failed to start bridge on port %d: %s" % [PORT, err])


func _exit_tree() -> void:
	for peer in _peers:
		peer.close()
	_peers.clear()
	_tcp_server.stop()


func _process(_delta: float) -> void:
	# 1. Accept any new incoming Python connection
	while _tcp_server.is_connection_available():
		var tcp := _tcp_server.take_connection()
		var ws := WebSocketPeer.new()
		if ws.accept_stream(tcp) == OK:
			_peers.append(ws)

	# 2. Poll active connections and handle JSON requests
	for i in range(_peers.size() - 1, -1, -1):
		var ws := _peers[i]
		ws.poll()
		var state := ws.get_ready_state()

		if state == WebSocketPeer.STATE_OPEN:
			while ws.get_available_packet_count() > 0:
				var raw := ws.get_packet().get_string_from_utf8()
				var reply := _handle_message(raw)
				ws.send_text(JSON.stringify(reply))
		elif state == WebSocketPeer.STATE_CLOSED:
			_peers.remove_at(i)


func _handle_message(raw: String) -> Dictionary:
	var parsed = JSON.parse_string(raw)
	if typeof(parsed) != TYPE_DICTIONARY:
		return {"id": "unknown", "status": "error", "error_code": "BAD_JSON", "error": "Invalid JSON"}

	var req_id: String = str(parsed.get("id", "unknown"))
	var op: String = str(parsed.get("operation", ""))

	# WHY: Strict allowlist—never execute arbitrary strings as GDScript.
	match op:
		"ping":
			return {
				"id": req_id,
				"status": "success",
				"data": {
					"message": "pong",
					"godot_version": Engine.get_version_info().get("string", "unknown")
				},
				"error": null
			}
		_:
			return {
				"id": req_id,
				"status": "error",
				"error_code": "OPERATION_NOT_SUPPORTED",
				"error": "Unknown operation: " + op
			}