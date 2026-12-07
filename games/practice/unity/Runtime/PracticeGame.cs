using System.Collections;
using System.Collections.Generic;
using DropShot.Core;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace DropShot.Games
{
    /// <summary>
    /// Practice Mode on the projector. The player rallies with the PUSUN machine (driven from the tablet);
    /// every real shot continues as a virtual ball into the court, with its speed, an animated landing ring
    /// and a fading heat map of recent landings.
    ///
    /// The game service (games/practice/service) computes each flight with the same physics as BallFlight
    /// and publishes game.practice.shot (result, landing, zone) and game.practice.state (stats). The ball
    /// shown here starts from the shot handoff immediately; its landing ring uses the service's landing so
    /// projector, tablet and stats always agree.
    /// Art (Codex): Games/practice/Environment, Games/practice/LandingMarker, shared DropShot/Court + TennisBall.
    /// </summary>
    [DropShotGame("practice")]
    public sealed class PracticeGame : DropShotGameBase
    {
        const int MaxMarkers = 40;
        static readonly Dictionary<string, Color> ResultColor = new Dictionary<string, Color>
        {
            { "in", UiKit.Lime }, { "net", UiKit.Amber }, { "long", UiKit.Red }, { "wide", UiKit.Red },
        };

        Transform _world;
        GameObject _markerArt;
        readonly LinkedList<Marker> _markers = new LinkedList<Marker>();
        readonly Dictionary<string, JToken> _shots = new Dictionary<string, JToken>();  // service results by shot_id
        readonly HashSet<string> _revealed = new HashSet<string>();
        bool _heatMapLoaded;

        // HUD (the projector is the only screen with information; the tablet is a controller)
        static readonly string[] StatKeys = { "shots", "in_pct", "net", "out", "avg_speed", "top_speed", "balls_per_min", "best_streak" };
        const int RecentCount = 10;
        Canvas _canvas;
        RectTransform _readout, _histBars;
        Text _speed, _unit, _result, _detail, _hint, _machineState, _machineSettings, _histTitle, _histMin, _histMax, _recentTitle;
        readonly Dictionary<string, Text> _statValues = new Dictionary<string, Text>();
        readonly Dictionary<string, Text> _statLabels = new Dictionary<string, Text>();
        readonly List<Image> _bars = new List<Image>();
        readonly List<Image> _recentBoxes = new List<Image>();
        readonly List<Text> _recentSpeeds = new List<Text>();
        JToken _lastStats;
        float _pop;

        sealed class Marker
        {
            public GameObject Go;
            public Material Material;
            public Color Color;
            public float Born;
        }

        // ------------------------------------------------------------------ lifecycle

        protected override void OnActivated()
        {
            _world = new GameObject("World").transform;
            _world.SetParent(transform, false);
            SceneKit.BuildCourt(_world);
            SceneKit.PlaceAtCourtCentre("Games/practice/Environment", _world);
            var cam = SceneKit.BuildProjectorCamera(_world);
            cam.backgroundColor = UiKit.Background;
            AddLight(new Vector3(55f, -25f, 0f), 1.1f);
            AddLight(new Vector3(35f, 160f, 0f), 0.35f);
            RenderSettings.ambientLight = new Color(0.32f, 0.36f, 0.42f);
            _markerArt = SceneKit.LoadArt("Games/practice/LandingMarker");

            BuildHud();
            Localization.Changed += RefreshTexts;
            RefreshTexts();
            if (Platform.LastMachineStatus != null) OnMachineStatus(Platform.LastMachineStatus);
        }

        protected override void OnDeactivated()
        {
            Localization.Changed -= RefreshTexts;
        }

        void AddLight(Vector3 euler, float intensity)
        {
            var light = new GameObject("Light").AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = intensity;
            light.transform.SetParent(_world, false);
            light.transform.rotation = Quaternion.Euler(euler);
        }

        protected override void OnSession(SessionControl session)
        {
            if (session.Action != "start") return;
            ClearMarkers();
            _shots.Clear();
            _revealed.Clear();
            ShowWaiting();
        }

        // ------------------------------------------------------------------ shots

        protected override void OnShot(ShotHandoff shot)
        {
            var ball = SceneKit.SpawnBall(shot, _world);
            AddTrail(ball.gameObject);
            ball.FirstBounce += (b, at) => Reveal(shot.ShotId, at, null);
            ball.HitNet += (b, at) => Reveal(shot.ShotId, new Vector3(at.x, 0f, at.z), "net");
            _hint.text = "";
            ShowSpeed(shot.SpeedKph);  // known at impact; the result appears when the ball lands
        }

        public override void OnGameMessage(string subject, JToken data)
        {
            if (subject == $"game.{GameId}.shot")
            {
                var id = (string)data["shot_id"];
                if (string.IsNullOrEmpty(id)) return;
                _shots[id] = data;
                ShowSpeed((float)data["speed_kph"]);
                StartCoroutine(RevealLater(id, (float?)data["flight_time_s"] ?? 0.6f));
            }
            else if (subject == $"game.{GameId}.state")
            {
                var state = data["state"];
                if (state == null) return;
                _lastStats = state;
                RefreshStats();
                if (!_heatMapLoaded) LoadHeatMap(state["landings"] as JArray);
            }
        }

        IEnumerator RevealLater(string shotId, float flightTime)
        {
            yield return new WaitForSeconds(flightTime + 0.25f);  // fallback if no Unity ball landed (e.g. joined mid-flight)
            Reveal(shotId, null, null);
        }

        /// <summary>Show the landing once per shot: ring + result. Prefers the service's landing point.</summary>
        void Reveal(string shotId, Vector3? unityPoint, string unityResult)
        {
            if (!_revealed.Add(shotId)) return;
            _shots.TryGetValue(shotId, out var data);
            string result = (string)data?["result"] ?? unityResult;
            Vector3 point;
            if (data?["landing_m"] is JArray landing && landing.Count >= 2)
                point = SceneKit.FromCourt((float)landing[0], (float)landing[1]);
            else if (unityPoint.HasValue)
                point = unityPoint.Value;
            else
                return;
            if (result == null)
            {
                var court = SceneKit.ToCourt(point);
                result = SceneKit.InSinglesCourtFarHalf(court) ? "in" : court.y > SceneKit.CourtLength ? "long" : "wide";
            }
            AddMarker(point, result, fresh: true);
            ShowResult(result, data);
        }

        void AddTrail(GameObject ball)
        {
            var trail = ball.AddComponent<TrailRenderer>();
            trail.time = 0.45f;
            trail.startWidth = 0.09f;
            trail.endWidth = 0f;
            trail.minVertexDistance = 0.05f;
            trail.material = UnlitMaterial(new Color(UiKit.Lime.r, UiKit.Lime.g, UiKit.Lime.b, 0.85f), transparent: true);
            trail.startColor = new Color(1f, 1f, 1f, 0.9f);
            trail.endColor = new Color(1f, 1f, 1f, 0f);
        }

        // ------------------------------------------------------------------ landing markers (heat map)

        void LoadHeatMap(JArray landings)
        {
            _heatMapLoaded = true;
            if (landings == null || _markers.Count > 0) return;
            foreach (var l in landings)
                AddMarker(SceneKit.FromCourt((float)l["x"], (float)l["y"]), (string)l["result"], fresh: false);
        }

        void AddMarker(Vector3 point, string result, bool fresh)
        {
            var color = ResultColor.TryGetValue(result ?? "", out var c) ? c : UiKit.Red;
            GameObject go;
            if (_markerArt != null)
            {
                go = Instantiate(_markerArt, _world);
            }
            else
            {
                go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);  // 1 m wide, 2 m tall
                go.transform.SetParent(_world, false);
                Destroy(go.GetComponent<Collider>());
                go.transform.localScale = new Vector3(0.6f, 0.005f, 0.6f);
            }
            go.name = $"Landing {result}";
            go.transform.position = point + new Vector3(0f, 0.012f, 0f);  // just above the court lines
            var material = UnlitMaterial(color, transparent: true);
            foreach (var r in go.GetComponentsInChildren<Renderer>()) r.sharedMaterial = material;
            var marker = new Marker { Go = go, Material = material, Color = color, Born = fresh ? Time.time : -100f };
            _markers.AddLast(marker);
            while (_markers.Count > MaxMarkers)
            {
                Destroy(_markers.First.Value.Go);
                _markers.RemoveFirst();
            }
        }

        void ClearMarkers()
        {
            foreach (var m in _markers) Destroy(m.Go);
            _markers.Clear();
        }

        void Update()
        {
            // newest ring pops and pulses; older ones settle into a dim heat map that fades with age
            int index = 0;
            int count = _markers.Count;
            foreach (var m in _markers)
            {
                float age = Time.time - m.Born;
                float rank = count <= 1 ? 1f : (float)index / (count - 1);  // 0 oldest .. 1 newest
                float scale = 0.55f;
                float alpha = Mathf.Lerp(0.18f, 0.6f, rank);
                if (age < 1.2f)
                {
                    float k = age / 1.2f;
                    scale = Mathf.Lerp(0.2f, 1.6f, Mathf.Sqrt(k)) * (1f + 0.15f * Mathf.Sin(k * Mathf.PI * 3f));
                    alpha = Mathf.Lerp(1f, 0.85f, k);
                }
                else if (index == count - 1)
                {
                    scale = 1f;
                    alpha = 0.85f;
                }
                var baseScale = _markerArt != null ? Vector3.one : new Vector3(0.6f, 0.005f, 0.6f);
                m.Go.transform.localScale = new Vector3(baseScale.x * scale, baseScale.y, baseScale.z * scale);
                SetColor(m.Material, new Color(m.Color.r, m.Color.g, m.Color.b, alpha));
                index++;
            }

            if (_pop > 0f)
            {
                _pop = Mathf.Max(0f, _pop - Time.deltaTime * 2.5f);
                float s = 1f + 0.18f * Mathf.Sin(_pop * Mathf.PI);
                _readout.localScale = new Vector3(s, s, 1f);
            }
        }

        // ------------------------------------------------------------------ materials (URP, with fallbacks)

        static Material UnlitMaterial(Color color, bool transparent)
        {
            var shader = Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Sprites/Default") ?? Shader.Find("Unlit/Color");
            var m = new Material(shader);
            if (transparent && shader.name == "Universal Render Pipeline/Unlit")
            {
                m.SetFloat("_Surface", 1f);
                m.SetFloat("_Blend", 0f);
                m.SetFloat("_SrcBlend", (float)UnityEngine.Rendering.BlendMode.SrcAlpha);
                m.SetFloat("_DstBlend", (float)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
                m.SetFloat("_ZWrite", 0f);
                m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                m.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
            }
            SetColor(m, color);
            return m;
        }

        static void SetColor(Material m, Color c)
        {
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            if (m.HasProperty("_Color")) m.SetColor("_Color", c);
        }

        // ------------------------------------------------------------------ HUD
        // Layout (1920 x 1080 reference): last shot top-left, recent shots under it, session stats
        // top-right, machine bottom-left, speed histogram bottom-right, hint lower centre.

        static Color PanelColor => new Color(UiKit.Panel.r, UiKit.Panel.g, UiKit.Panel.b, 0.78f);

        void BuildHud()
        {
            _canvas = UiKit.CreateCanvas("PracticeHud", transform, 5);
            var root = UiKit.Stretch(_canvas.transform, "Root");

            // last shot: speed, result, zone / net clearance / depth
            _readout = UiKit.Box(root, "Readout", new Vector2(0, 1), new Vector2(60, -50), new Vector2(640, 340));
            _readout.pivot = new Vector2(0, 1);
            UiKit.Fill(_readout, PanelColor);
            _speed = UiKit.Label(UiKit.Box(_readout, "Speed", new Vector2(0, 1), new Vector2(30, -10), new Vector2(330, 170)), "T", "—", 150, Color.white, TextAnchor.UpperLeft, FontStyle.Bold);
            _unit = UiKit.Label(UiKit.Box(_readout, "Unit", new Vector2(0, 1), new Vector2(350, -95), new Vector2(270, 60)), "T", "", 40, UiKit.Muted);
            _result = UiKit.Label(UiKit.Box(_readout, "Result", new Vector2(0, 1), new Vector2(32, -175), new Vector2(580, 70)), "T", "", 58, UiKit.Lime, TextAnchor.UpperLeft, FontStyle.Bold);
            _detail = UiKit.Label(UiKit.Box(_readout, "Detail", new Vector2(0, 1), new Vector2(34, -245), new Vector2(580, 84)), "T", "", 27, UiKit.Muted);

            // the last few shots, newest on the right: colour = result, number = km/h
            var recent = UiKit.Box(root, "Recent", new Vector2(0, 1), new Vector2(60, -405), new Vector2(640, 110));
            UiKit.Fill(recent, PanelColor);
            _recentTitle = UiKit.Label(UiKit.Box(recent, "Title", new Vector2(0, 1), new Vector2(18, -8), new Vector2(600, 30)), "T", "", 22, UiKit.Muted);
            for (int i = 0; i < RecentCount; i++)
            {
                var cell = UiKit.Box(recent, $"Shot{i}", new Vector2(0, 0), new Vector2(18 + i * 61, 12), new Vector2(54, 54));
                _recentBoxes.Add(UiKit.Fill(cell, new Color(1, 1, 1, 0.06f)));
                _recentSpeeds.Add(UiKit.Label(cell, "T", "", 20, UiKit.Background, TextAnchor.MiddleCenter, FontStyle.Bold));
            }

            // session stats, two rows of four
            var stats = UiKit.Box(root, "Stats", new Vector2(1, 1), new Vector2(-60, -50), new Vector2(780, 270));
            UiKit.Fill(stats, PanelColor);
            for (int i = 0; i < StatKeys.Length; i++)
            {
                int col = i % 4, row = i / 4;
                var cell = UiKit.Rect(stats, StatKeys[i], new Vector2(col / 4f, 1f - (row + 1) / 2f), new Vector2((col + 1) / 4f, 1f - row / 2f),
                    new Vector2(18, 10), new Vector2(-8, -10));
                _statValues[StatKeys[i]] = UiKit.Label(UiKit.Rect(cell, "V", new Vector2(0, 0.42f), Vector2.one), "T", "—", 54, Color.white, TextAnchor.LowerLeft, FontStyle.Bold);
                _statLabels[StatKeys[i]] = UiKit.Label(UiKit.Rect(cell, "L", Vector2.zero, new Vector2(1, 0.4f)), "T", "", 21, UiKit.Muted, TextAnchor.UpperLeft);
            }

            // machine as set from the tablet
            var machine = UiKit.Box(root, "Machine", new Vector2(0, 0), new Vector2(60, 50), new Vector2(760, 120));
            UiKit.Fill(machine, PanelColor);
            _machineState = UiKit.Label(UiKit.Box(machine, "State", new Vector2(0, 1), new Vector2(22, -12), new Vector2(720, 46)), "T", "", 34, UiKit.Muted, TextAnchor.UpperLeft, FontStyle.Bold);
            _machineSettings = UiKit.Label(UiKit.Box(machine, "Settings", new Vector2(0, 0), new Vector2(22, 14), new Vector2(720, 40)), "T", "", 25, UiKit.TextColor, TextAnchor.LowerLeft);

            // speed histogram
            var hist = UiKit.Box(root, "Histogram", new Vector2(1, 0), new Vector2(-60, 50), new Vector2(640, 250));
            UiKit.Fill(hist, PanelColor);
            _histTitle = UiKit.Label(UiKit.Box(hist, "Title", new Vector2(0, 1), new Vector2(18, -8), new Vector2(600, 32)), "T", "", 22, UiKit.Muted);
            _histBars = UiKit.Rect(hist, "Bars", Vector2.zero, Vector2.one, new Vector2(18, 44), new Vector2(-18, -48));
            _histMin = UiKit.Label(UiKit.Box(hist, "Min", new Vector2(0, 0), new Vector2(18, 10), new Vector2(200, 30)), "T", "", 20, UiKit.Muted, TextAnchor.LowerLeft);
            _histMax = UiKit.Label(UiKit.Box(hist, "Max", new Vector2(1, 0), new Vector2(-18, 10), new Vector2(240, 30)), "T", "", 20, UiKit.Muted, TextAnchor.LowerRight);

            var hint = UiKit.Box(root, "Hint", new Vector2(0.5f, 0), new Vector2(0, 300), new Vector2(1100, 120));
            _hint = UiKit.Label(hint, "T", "", 40, UiKit.TextColor, TextAnchor.MiddleCenter);
            _hint.gameObject.AddComponent<Shadow>().effectDistance = new Vector2(2, -2);
        }

        void RefreshTexts()
        {
            _unit.text = Localization.T("common.kmh");
            foreach (var pair in _statLabels) pair.Value.text = Localization.G(GameId, pair.Key);
            _recentTitle.text = Localization.G(GameId, "last_shots");
            _histTitle.text = Localization.G(GameId, "speed");
            if (_shots.Count == 0) ShowWaiting();
            RefreshStats();
            if (Platform.LastMachineStatus != null) OnMachineStatus(Platform.LastMachineStatus);
        }

        void ShowWaiting()
        {
            _speed.text = "—";
            _result.text = "";
            _detail.text = "";
            _hint.text = Localization.G(GameId, "hint");
        }

        void ShowSpeed(float kph)
        {
            _speed.text = Mathf.RoundToInt(kph).ToString();
            _result.text = "";
            _detail.text = "";
            _pop = 1f;
        }

        void ShowResult(string result, JToken data)
        {
            _result.text = Localization.G(GameId, $"result.{result}");
            _result.color = ResultColor.TryGetValue(result, out var c) ? c : UiKit.Red;
            var m = Localization.T("common.m");
            var parts = new List<string>();
            var zone = (string)data?["zone"];
            if (!string.IsNullOrEmpty(zone)) parts.Add(Localization.G(GameId, $"zone.{zone}"));
            var clearance = (float?)data?["net_clearance_m"];
            if (clearance.HasValue && result != "net")
                parts.Add($"{Localization.G(GameId, "net_clearance")} {(clearance.Value > 0 ? "+" : "")}{clearance.Value:0.00} {m}");
            if (result != "net" && data?["landing_m"] is JArray landing && landing.Count >= 2)
            {
                float depth = (float)landing[1] - SceneKit.CourtLength / 2f;  // metres past the net
                parts.Add($"{Localization.G(GameId, "depth")} {depth:0.0} {m}");
            }
            _detail.text = string.Join("  ·  ", parts);
            _pop = 1f;
        }

        void RefreshStats()
        {
            var s = _lastStats;
            if (s == null) return;
            _statValues["shots"].text = ((int?)s["shots"] ?? 0).ToString();
            var inPct = (float?)s["in_pct"];
            _statValues["in_pct"].text = inPct.HasValue ? $"{Mathf.RoundToInt(inPct.Value)}%" : "—";
            _statValues["net"].text = ((int?)s["net"] ?? 0).ToString();
            _statValues["out"].text = ((int?)s["out"] ?? 0).ToString();
            _statValues["avg_speed"].text = Speed((float?)s["avg_speed_kph"]);
            _statValues["top_speed"].text = Speed((float?)s["max_speed_kph"]);
            _statValues["balls_per_min"].text = ((int?)(float?)s["balls_per_min"] ?? 0).ToString();
            _statValues["best_streak"].text = ((int?)s["best_streak"] ?? 0).ToString();
            RefreshRecent(s["landings"] as JArray);
            RefreshHistogram(s["speed_histogram"]);
        }

        static string Speed(float? kph) => kph.HasValue ? Mathf.RoundToInt(kph.Value).ToString() : "—";

        void RefreshRecent(JArray landings)
        {
            int count = landings?.Count ?? 0;
            for (int i = 0; i < RecentCount; i++)
            {
                int index = count - RecentCount + i;  // oldest left, newest right
                var shot = index >= 0 ? landings[index] : null;
                var result = (string)shot?["result"];
                _recentBoxes[i].color = shot == null ? new Color(1, 1, 1, 0.06f)
                    : ResultColor.TryGetValue(result ?? "", out var c) ? c : UiKit.Red;
                var kph = (float?)shot?["speed_kph"];
                _recentSpeeds[i].text = kph.HasValue ? Mathf.RoundToInt(kph.Value).ToString() : "";
            }
        }

        void RefreshHistogram(JToken histogram)
        {
            var counts = histogram?["counts"] as JArray;
            if (counts == null || counts.Count == 0) return;
            if (_bars.Count != counts.Count)
            {
                foreach (var bar in _bars) Destroy(bar.gameObject);
                _bars.Clear();
                for (int i = 0; i < counts.Count; i++)
                {
                    var rt = UiKit.Rect(_histBars, $"Bin{i}", new Vector2((float)i / counts.Count, 0), new Vector2((float)(i + 1) / counts.Count, 0),
                        new Vector2(2, 0), new Vector2(-2, 0));
                    _bars.Add(UiKit.Fill(rt, UiKit.Lime));
                }
            }
            int max = 1;
            foreach (var c in counts) max = Mathf.Max(max, (int)c);
            for (int i = 0; i < counts.Count; i++)
            {
                float k = (int)counts[i] / (float)max;
                var rt = _bars[i].rectTransform;
                rt.anchorMax = new Vector2(rt.anchorMax.x, k);
                _bars[i].color = k > 0 ? UiKit.Lime : new Color(1, 1, 1, 0.06f);
                if (k == 0) rt.anchorMax = new Vector2(rt.anchorMax.x, 0.02f);
            }
            int start = (int?)histogram["start_kph"] ?? 0, bin = (int?)histogram["bin_kph"] ?? 10;
            var unit = Localization.T("common.kmh");
            _histMin.text = $"{start}";
            _histMax.text = $"{start + bin * counts.Count} {unit}";
        }

        public override void OnMachineStatus(MachineStatus m)
        {
            if (_machineState == null) return;
            string state;
            if (m.LastFault != null)
            {
                var key = $"machine.fault.{m.LastFault.Code}";
                state = $"{Localization.T("machine.fault")}: {(Localization.Has(key) ? Localization.T(key) : m.LastFault.Text)}";
                _machineState.color = UiKit.Red;
            }
            else if (m.Running) { state = Localization.T("machine.feeding"); _machineState.color = UiKit.Green; }
            else if (m.Connected && m.Armed) { state = Localization.T("machine.armed"); _machineState.color = UiKit.Lime; }
            else if (m.Connected) { state = Localization.T("machine.stopped"); _machineState.color = UiKit.Muted; }
            else { state = Localization.T("machine.disconnected"); _machineState.color = UiKit.Muted; }
            if (m.Backend == "simulated") state += $"  ·  {Localization.T("machine.simulated")}";
            _machineState.text = state;

            var parts = new List<string> { Localization.T("machine.mode.fixed") };  // the only mode until the drill upload is bench-tested
            if (Setting(m, "speed_level") is int speed) parts.Add($"{10 + 10 * speed} {Localization.T("common.kmh")}");
            if (Setting(m, "frequency_level") is int freq) parts.Add($"{Localization.T("machine.freq")} {freq}");
            if (Setting(m, "spin") is int spin)
                parts.Add(spin == 0 ? $"{Localization.T("machine.spin")} 0"
                    : spin < 0 ? $"{Localization.T("machine.backspin")} {-spin}" : $"{Localization.T("machine.topspin")} {spin}");
            if (m.BatteryRaw is int raw)
            {
                int bars = raw <= 4 ? Mathf.Max(0, raw) : Mathf.RoundToInt(Mathf.Min(100, raw) / 25f);
                parts.Add($"{Localization.T("machine.battery")} {bars}/4");
            }
            _machineSettings.text = string.Join("  ·  ", parts);
        }

        static int? Setting(MachineStatus m, string key) =>
            m.Settings != null && m.Settings.TryGetValue(key, out var value) ? value : null;
    }
}
