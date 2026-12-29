"""Game-feel-aware starter scripts. Values are @export so a designer can tune them in the Inspector."""

PLATFORMER = '''extends CharacterBody2D
## Platformer controller with the "feel" basics: acceleration, coyote time,
## jump buffering and variable jump height.

@export var max_speed := 220.0
@export var acceleration := 1600.0
@export var friction := 1800.0
@export var jump_velocity := -380.0
@export var gravity_scale := 1.0
@export var coyote_time := 0.1
@export var jump_buffer_time := 0.1
@export_range(0.0, 1.0) var jump_cut := 0.5

var _coyote := 0.0
var _buffer := 0.0
var _gravity: float = ProjectSettings.get_setting("physics/2d/default_gravity")


func _physics_process(delta: float) -> void:
    if is_on_floor():
        _coyote = coyote_time
    else:
        velocity.y += _gravity * gravity_scale * delta
        _coyote -= delta

    _buffer -= delta
    if Input.is_action_just_pressed("jump"):
        _buffer = jump_buffer_time

    if _buffer > 0.0 and _coyote > 0.0:
        velocity.y = jump_velocity
        _buffer = 0.0
        _coyote = 0.0

    if Input.is_action_just_released("jump") and velocity.y < 0.0:
        velocity.y *= jump_cut

    var dir := Input.get_axis("move_left", "move_right")
    if dir != 0.0:
        velocity.x = move_toward(velocity.x, dir * max_speed, acceleration * delta)
    else:
        velocity.x = move_toward(velocity.x, 0.0, friction * delta)

    move_and_slide()
'''

TOPDOWN = '''extends CharacterBody2D
## Top-down 8-direction controller with smooth acceleration.

@export var max_speed := 140.0
@export var acceleration := 1200.0
@export var friction := 1400.0


func _physics_process(delta: float) -> void:
    var dir := Input.get_vector("move_left", "move_right", "move_up", "move_down")
    if dir != Vector2.ZERO:
        velocity = velocity.move_toward(dir * max_speed, acceleration * delta)
    else:
        velocity = velocity.move_toward(Vector2.ZERO, friction * delta)
    move_and_slide()
'''

SCRIPTS = {"platformer": PLATFORMER, "topdown": TOPDOWN}

ACTIONS = {
    "platformer": {
        "move_left": ["A", "Left"],
        "move_right": ["D", "Right"],
        "jump": ["Space", "W", "Up"],
    },
    "topdown": {
        "move_left": ["A", "Left"],
        "move_right": ["D", "Right"],
        "move_up": ["W", "Up"],
        "move_down": ["S", "Down"],
    },
}
