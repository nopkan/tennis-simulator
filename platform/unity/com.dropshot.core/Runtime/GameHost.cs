using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// Boots automatically in any scene, connects to the platform and activates whichever game the
    /// platform says is active (players pick it on the tablet; the operator can also switch on the dashboard).
    /// With no active game the projector shows the HomeScreen. Text follows the language chosen on the
    /// tablet (Localization). Offline/dev: run the player with  -dropshotGame &lt;id&gt;  to activate a game
    /// without the platform. F1 toggles the debug overlay.
    /// </summary>
    public sealed class GameHost : MonoBehaviour
    {
        public static GameHost Instance { get; private set; }
        public PlatformClient Platform { get; private set; }
        public TrackReceiver Tracks { get; private set; }
        public Localization Strings { get; private set; }
        public HomeScreen Home { get; private set; }
        public DropShotGameBase ActiveGame { get; private set; }
        public IReadOnlyDictionary<string, Type> Games => _games;

        Dictionary<string, Type> _games = new Dictionary<string, Type>();
        bool _overlay = Debug.isDebugBuild || Application.isEditor;
        string _lastShot = "-";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            if (Instance != null || FindAnyObjectByType<GameHost>() != null) return;
            var go = new GameObject("DropShotHost");
            DontDestroyOnLoad(go);
            go.AddComponent<GameHost>();
        }

        void Awake()
        {
            Instance = this;
            Platform = GetComponent<PlatformClient>();
            if (Platform == null) Platform = gameObject.AddComponent<PlatformClient>();
            Tracks = GetComponent<TrackReceiver>();
            if (Tracks == null) Tracks = gameObject.AddComponent<TrackReceiver>();
            Strings = gameObject.AddComponent<Localization>();
            _games = DiscoverGames();
            Debug.Log($"[DropShot] games compiled in: {string.Join(", ", _games.Keys)}");

            var home = new GameObject("HomeScreen");
            home.transform.SetParent(transform, false);
            Home = home.AddComponent<HomeScreen>();
            Home.Init(Platform);
            Strings.Use("en", Platform.HttpBase);  // default until the platform says otherwise

            Platform.UiStateReceived += ui => Strings.Use(ui.Language, Platform.HttpBase);
            Platform.HelloReceived += hello =>
            {
                Strings.Use(hello.Ui?.Language ?? Localization.Language, Platform.HttpBase, reload: true);  // games may have changed
                Activate(hello.ActiveGame);
            };
            Platform.GameActivated += activated => Activate(activated.GameId);
            Platform.ShotHandoffReceived += shot =>
            {
                _lastShot = $"{shot.SpeedKph:F0} km/h {shot.ImpactKind}";
                if (ActiveGame != null) ActiveGame.HandleShot(shot);
            };
            Platform.SessionControlReceived += s => { if (ActiveGame != null) ActiveGame.HandleSession(s); };
            Platform.MachineStatusReceived += m => { if (ActiveGame != null) ActiveGame.OnMachineStatus(m); };
            Platform.MessageReceived += (subject, data) =>
            {
                if (ActiveGame != null && subject.StartsWith($"game.{ActiveGame.GameId}.")) ActiveGame.OnGameMessage(subject, data);
            };
            Tracks.TrackReceived += t => { if (ActiveGame != null) ActiveGame.OnTrackUpdate(t); };

            var cli = CommandLineGame();
            if (cli != null) Activate(cli);
            else Home.Show(true);
        }

        static Dictionary<string, Type> DiscoverGames()
        {
            var found = new Dictionary<string, Type>();
            foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
            {
                Type[] types;
                try { types = assembly.GetTypes(); }
                catch (ReflectionTypeLoadException e) { types = e.Types.Where(t => t != null).ToArray(); }
                foreach (var type in types)
                {
                    if (!typeof(DropShotGameBase).IsAssignableFrom(type) || type.IsAbstract) continue;
                    var attr = type.GetCustomAttribute<DropShotGameAttribute>();
                    if (attr == null) continue;
                    if (found.ContainsKey(attr.Id)) Debug.LogError($"[DropShot] duplicate game id {attr.Id}");
                    found[attr.Id] = type;
                }
            }
            return found;
        }

        static string CommandLineGame()
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-dropshotGame") return args[i + 1];
            return null;
        }

        public void Activate(string gameId)
        {
            if (ActiveGame != null && ActiveGame.GameId == gameId) return;
            if (ActiveGame != null)
            {
                ActiveGame.Deactivate();
                Destroy(ActiveGame.gameObject);
                ActiveGame = null;
            }
            if (string.IsNullOrEmpty(gameId))
            {
                Home.Show(true);
                return;
            }
            if (!_games.TryGetValue(gameId, out var type))
            {
                Debug.LogError($"[DropShot] game '{gameId}' is active on the platform but its Unity package is not in Packages/manifest.json");
                Home.Show(true);
                return;
            }
            Home.Show(false);
            var go = new GameObject($"Game {gameId}");
            ActiveGame = (DropShotGameBase)go.AddComponent(type);
            ActiveGame.Init(gameId, this);
            Debug.Log($"[DropShot] activated {gameId}");
        }

        void Update()
        {
            if (UnityEngine.InputSystem.Keyboard.current != null && UnityEngine.InputSystem.Keyboard.current.f1Key.wasPressedThisFrame)
                _overlay = !_overlay;
        }

        void OnGUI()
        {
            if (!_overlay) return;
            var m = Platform.LastMachineStatus;
            GUI.Box(new Rect(10, 10, 330, 92), GUIContent.none);
            GUI.Label(new Rect(18, 14, 320, 20), $"Platform: {(Platform.Connected ? "connected" : "OFFLINE")}   Game: {ActiveGame?.GameId ?? "-"}");
            GUI.Label(new Rect(18, 34, 320, 20), $"Tracks rx: {Tracks.Received}   Last shot: {_lastShot}");
            GUI.Label(new Rect(18, 54, 320, 20), m == null ? "Machine: -" : $"Machine: {(m.Connected ? "connected" : "offline")} {(m.Armed ? "ARMED" : "safe")} {(m.Running ? "FEEDING" : "")}");
            GUI.Label(new Rect(18, 74, 320, 20), RoomSpace.Room.IsExample ? "Room: EXAMPLE geometry (not surveyed)" : "Room: site config");
        }
    }
}
