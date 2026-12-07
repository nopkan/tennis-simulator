// C# mirrors of platform/python/src/dropshot_platform/events.py (schema_version 1).
// JSON Schemas: contracts/schemas/*.schema.json. Keep field names identical (snake_case on the wire).
// All *_m / *_mps arrays are RoomXYZ_m: X left->right, Y away from the screen, Z up. Convert with RoomSpace.

using System.Collections.Generic;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace DropShot.Core
{
    public sealed class Envelope
    {
        [JsonProperty("subject")] public string Subject;
        [JsonProperty("data")] public JToken Data;
    }

    public sealed class RoomInfo
    {
        [JsonProperty("screen_center_x_m")] public float ScreenCenterX = 3.25f;
        [JsonProperty("screen_left_x_m")] public float ScreenLeftX = 0.25f;
        [JsonProperty("screen_width_m")] public float ScreenWidth = 6.0f;
        [JsonProperty("screen_bottom_z_m")] public float ScreenBottomZ = 0.3f;
        [JsonProperty("screen_height_m")] public float ScreenHeight = 3.4f;
        [JsonProperty("baseline_y_m")] public float BaselineY = 10.0f;
        [JsonProperty("player_x_m")] public float PlayerX = 3.25f;
        [JsonProperty("eye_height_m")] public float EyeHeight = 1.6f;
        [JsonProperty("gravity_mps2")] public float Gravity = 9.81f;
        [JsonProperty("drag_k_per_m")] public float DragK = 0f;   // config/room*.yaml physics; game services use the same
        [JsonProperty("is_example")] public bool IsExample = true;
    }

    public sealed class Hello
    {
        [JsonProperty("active_game")] public string ActiveGame;
        [JsonProperty("unity_package")] public string UnityPackage;
        [JsonProperty("session_id")] public string SessionId;
        [JsonProperty("udp_track_port")] public int UdpTrackPort;
        [JsonProperty("room")] public RoomInfo Room;
        [JsonProperty("ui")] public UiState Ui;
        [JsonProperty("games")] public List<PlayerGame> Games = new List<PlayerGame>();
    }

    /// <summary>platform.ui.state: language + tablet controller info, shared by projector and tablet.</summary>
    public sealed class UiState
    {
        [JsonProperty("language")] public string Language = "en";
        [JsonProperty("languages")] public List<string> Languages = new List<string> { "en", "th", "zh" };
        [JsonProperty("controllers_connected")] public int ControllersConnected;
        [JsonProperty("controller_url")] public string ControllerUrl;   // http://<pc-lan-ip>:8780/
        [JsonProperty("pairing_pin")] public string PairingPin;         // only sent to Unity/operator, never to tablets
    }

    /// <summary>A game on the player home screen (hello.games). Names come from i18n "game.&lt;id&gt;.name".</summary>
    public sealed class PlayerGame
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("name")] public string Name;
        [JsonProperty("order")] public int Order;
        [JsonProperty("tile")] public string Tile;          // gateway URL path of the tile image, or null
        [JsonProperty("active")] public bool Active;
    }

    public sealed class GameActivated
    {
        [JsonProperty("game_id")] public string GameId;
        [JsonProperty("unity_package")] public string UnityPackage;
    }

    public sealed class SessionControl
    {
        [JsonProperty("action")] public string Action;
        [JsonProperty("session_id")] public string SessionId;
        [JsonProperty("game_id")] public string GameId;
        [JsonProperty("player_id")] public string PlayerId;
    }

    public sealed class TrackUpdate
    {
        [JsonProperty("track_id")] public string TrackId;
        [JsonProperty("sequence")] public long Sequence;
        [JsonProperty("capture_monotonic_ns")] public long CaptureMonotonicNs;
        [JsonProperty("position_m")] public float[] PositionM;
        [JsonProperty("velocity_mps")] public float[] VelocityMps;
        [JsonProperty("confidence")] public float Confidence;
        [JsonProperty("measurement_kind")] public string MeasurementKind;

        public Vector3 PositionRoom => RoomSpace.Vec(PositionM);
        public Vector3 VelocityRoom => RoomSpace.Vec(VelocityMps);
    }

    public sealed class ShotHandoff
    {
        [JsonProperty("event_id")] public string EventId;
        [JsonProperty("session_id")] public string SessionId;
        [JsonProperty("shot_id")] public string ShotId;
        [JsonProperty("track_id")] public string TrackId;
        [JsonProperty("impact_monotonic_ns")] public long ImpactMonotonicNs;
        [JsonProperty("calibration_id")] public string CalibrationId;
        [JsonProperty("screen_contact_m")] public float[] ScreenContactM;
        [JsonProperty("screen_uv")] public float[] ScreenUv;
        [JsonProperty("velocity_mps")] public float[] VelocityMps;
        [JsonProperty("speed_kph")] public float SpeedKph;
        [JsonProperty("impact_kind")] public string ImpactKind;
        [JsonProperty("confidence")] public float Confidence;
        [JsonProperty("spin_rpm")] public float? SpinRpm;
        [JsonProperty("quality_flags")] public List<string> QualityFlags = new List<string>();

        public Vector3 ContactRoom => RoomSpace.Vec(ScreenContactM);
        public Vector3 VelocityRoom => RoomSpace.Vec(VelocityMps);
    }

    public sealed class MachineFault
    {
        [JsonProperty("code")] public int Code;
        [JsonProperty("text")] public string Text;
    }

    public sealed class MachineStatus
    {
        [JsonProperty("backend")] public string Backend;
        [JsonProperty("connected")] public bool Connected;
        [JsonProperty("device_name")] public string DeviceName;
        [JsonProperty("armed")] public bool Armed;
        [JsonProperty("running")] public bool Running;
        [JsonProperty("battery_raw")] public int? BatteryRaw;
        [JsonProperty("last_fault")] public MachineFault LastFault;
        [JsonProperty("settings")] public Dictionary<string, int?> Settings = new Dictionary<string, int?>();
    }

    /// <summary>Request to the ball machine. Only the active game may send it; "start" also needs operator arming.</summary>
    [JsonObject(ItemNullValueHandling = NullValueHandling.Ignore)]
    public sealed class MachineCommand
    {
        [JsonProperty("action")] public string Action; // start|stop|set_speed|set_frequency|set_spin|aim|query_power
        [JsonProperty("level")] public int? Level;
        [JsonProperty("spin")] public int? Spin;
        [JsonProperty("aim_lr")] public int? AimLr;
        [JsonProperty("aim_ud")] public int? AimUd;
        [JsonProperty("requested_by")] public string RequestedBy;

        public static MachineCommand Stop() => new MachineCommand { Action = "stop" };
        public static MachineCommand Start() => new MachineCommand { Action = "start" };
        public static MachineCommand Speed(int level) => new MachineCommand { Action = "set_speed", Level = level };
        public static MachineCommand Frequency(int level) => new MachineCommand { Action = "set_frequency", Level = level };
        public static MachineCommand SpinLevel(int spin) => new MachineCommand { Action = "set_spin", Spin = spin };
    }

    public sealed class MachineAck
    {
        [JsonProperty("command_event_id")] public string CommandEventId;
        [JsonProperty("accepted")] public bool Accepted;
        [JsonProperty("reason")] public string Reason;
    }

    /// <summary>Unity is authoritative for virtual results. Published on game.&lt;id&gt;.result.</summary>
    [JsonObject(ItemNullValueHandling = NullValueHandling.Ignore)]
    public sealed class GameShotResult
    {
        [JsonProperty("schema_version")] public int SchemaVersion = 1;
        [JsonProperty("event")] public string Event = "game.shot_result";
        [JsonProperty("source")] public string Source = "unity";
        [JsonProperty("game_id")] public string GameId;
        [JsonProperty("shot_id")] public string ShotId;
        [JsonProperty("session_id")] public string SessionId;
        [JsonProperty("landing_m")] public float[] LandingM;   // virtual court coords (x across, y along), metres
        [JsonProperty("result")] public string Result = "unknown"; // in|out|net|target_hit|miss|unknown
        [JsonProperty("score_delta")] public int ScoreDelta;
        [JsonProperty("details")] public Dictionary<string, object> Details = new Dictionary<string, object>();
    }
}
