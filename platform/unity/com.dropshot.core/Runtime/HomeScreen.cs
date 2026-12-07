using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace DropShot.Core
{
    /// <summary>
    /// Projector home screen, shown whenever no game is active. Players pick the game and the language on
    /// the Android tablet; this screen mirrors it: game tiles, the current language, and how to connect a
    /// tablet (URL, PIN, QR). Art: DropShot/UI/HomeBackground + DropShot/UI/Logo (Codex), game tiles from
    /// the gateway (/art/games/&lt;id&gt;/Tile.png). All text comes from Localization.
    /// </summary>
    public sealed class HomeScreen : MonoBehaviour
    {
        PlatformClient _platform;
        Canvas _canvas;
        Camera _camera;
        RectTransform _root;
        RawImage _background;
        Text _title, _subtitle, _empty, _connectTitle, _connectHint, _pin, _tablets, _offline;
        RawImage _qr;
        RectTransform _tiles, _languages;
        readonly List<Text> _languageLabels = new List<Text>();
        readonly Dictionary<string, Texture2D> _tileTextures = new Dictionary<string, Texture2D>();
        List<PlayerGame> _games = new List<PlayerGame>();
        string _qrPin;
        bool _visible = true;

        public void Init(PlatformClient platform)
        {
            _platform = platform;
            Build();
            _platform.HelloReceived += hello => { _games = hello.Games ?? new List<PlayerGame>(); RebuildTiles(); };
            _platform.UiStateReceived += _ => RefreshUi();
            Localization.Changed += OnLanguageChanged;
            RefreshTexts();
        }

        void OnDestroy() => Localization.Changed -= OnLanguageChanged;

        void OnLanguageChanged()
        {
            RefreshTexts();
            RebuildTiles();
        }

        public void Show(bool visible)
        {
            _visible = visible;
            if (_canvas != null) _canvas.enabled = visible;
            if (_camera != null) _camera.enabled = visible;
            if (visible) RefreshUi();
        }

        // ------------------------------------------------------------------ build

        void Build()
        {
            var camGo = new GameObject("HomeCamera");
            camGo.transform.SetParent(transform, false);
            _camera = camGo.AddComponent<Camera>();
            _camera.clearFlags = CameraClearFlags.SolidColor;
            _camera.backgroundColor = UiKit.Background;
            _camera.cullingMask = 0;  // draws nothing but the clear colour; the UI is an overlay canvas
            _camera.depth = -50;

            _canvas = UiKit.CreateCanvas("HomeCanvas", transform, 10);
            _root = UiKit.Stretch(_canvas.transform, "Root");

            var bg = UiKit.Stretch(_root, "Background");
            _background = UiKit.Picture(bg, Resources.Load<Texture2D>("DropShot/UI/HomeBackground"));
            UiKit.Fill(UiKit.Stretch(_root, "Shade"), new Color(0.04f, 0.06f, 0.08f, 0.45f));

            var logoTex = Resources.Load<Texture2D>("DropShot/UI/Logo");
            var logo = UiKit.Box(_root, "Logo", new Vector2(0, 1), new Vector2(70, -40), new Vector2(360, 180));
            if (logoTex != null) UiKit.Picture(logo, logoTex);
            else UiKit.Label(logo, "Text", "DROP SHOT", 64, UiKit.Lime, TextAnchor.MiddleLeft, FontStyle.Bold);

            _languages = UiKit.Box(_root, "Languages", new Vector2(1, 1), new Vector2(-70, -70), new Vector2(560, 64));
            var layout = _languages.gameObject.AddComponent<HorizontalLayoutGroup>();
            layout.spacing = 12;
            layout.childAlignment = TextAnchor.MiddleRight;
            layout.childControlWidth = layout.childControlHeight = true;
            layout.childForceExpandWidth = false;

            var heading = UiKit.Box(_root, "Heading", new Vector2(0, 1), new Vector2(80, -250), new Vector2(1400, 160));
            _title = UiKit.Label(heading, "Title", "", 76, UiKit.TextColor, TextAnchor.UpperLeft, FontStyle.Bold);
            var sub = UiKit.Box(_root, "Subtitle", new Vector2(0, 1), new Vector2(82, -350), new Vector2(1400, 60));
            _subtitle = UiKit.Label(sub, "Text", "", 34, UiKit.Muted);

            _tiles = UiKit.Box(_root, "Tiles", new Vector2(0, 1), new Vector2(80, -440), new Vector2(1760, 470));
            var row = _tiles.gameObject.AddComponent<HorizontalLayoutGroup>();
            row.spacing = 40;
            row.childAlignment = TextAnchor.UpperLeft;
            row.childControlWidth = row.childControlHeight = false;
            row.childForceExpandWidth = row.childForceExpandHeight = false;
            var emptyBox = UiKit.Box(_root, "Empty", new Vector2(0, 1), new Vector2(80, -440), new Vector2(1200, 60));
            _empty = UiKit.Label(emptyBox, "Text", "", 34, UiKit.Muted);

            // tablet pairing box (bottom right)
            var card = UiKit.Box(_root, "Connect", new Vector2(1, 0), new Vector2(-70, 60), new Vector2(760, 300));
            UiKit.Fill(card, new Color(UiKit.Panel.r, UiKit.Panel.g, UiKit.Panel.b, 0.92f));
            var qrBox = UiKit.Box(card, "QR", new Vector2(0, 0.5f), new Vector2(30, 0), new Vector2(240, 240));
            UiKit.Fill(qrBox, Color.white);
            _qr = UiKit.Picture(UiKit.Stretch(qrBox, "Code", 8), null);
            var info = UiKit.Rect(card, "Info", Vector2.zero, Vector2.one, new Vector2(300, 24), new Vector2(-24, -24));
            _connectTitle = UiKit.Label(UiKit.Box(info, "T", new Vector2(0, 1), Vector2.zero, new Vector2(436, 50)), "Text", "", 34, UiKit.TextColor, TextAnchor.UpperLeft, FontStyle.Bold);
            _connectHint = UiKit.Label(UiKit.Box(info, "H", new Vector2(0, 1), new Vector2(0, -56), new Vector2(436, 100)), "Text", "", 25, UiKit.Muted);
            _pin = UiKit.Label(UiKit.Box(info, "P", new Vector2(0, 1), new Vector2(0, -150), new Vector2(436, 70)), "Text", "", 58, UiKit.Lime, TextAnchor.UpperLeft, FontStyle.Bold);
            _tablets = UiKit.Label(UiKit.Box(info, "N", new Vector2(0, 0), Vector2.zero, new Vector2(436, 36)), "Text", "", 25, UiKit.TextColor, TextAnchor.LowerLeft);

            var offline = UiKit.Box(_root, "Offline", new Vector2(0, 0), new Vector2(80, 60), new Vector2(900, 50));
            _offline = UiKit.Label(offline, "Text", "", 30, UiKit.Amber, TextAnchor.LowerLeft, FontStyle.Bold);
        }

        void Update()
        {
            if (!_visible) return;
            UiKit.Cover(_background);
            bool online = _platform != null && _platform.Connected;
            _offline.text = online ? "" : Localization.T("common.offline");
        }

        // ------------------------------------------------------------------ refresh

        void RefreshTexts()
        {
            _title.text = Localization.T("home.title");
            _subtitle.text = Localization.T("home.subtitle");
            _connectTitle.text = Localization.T("home.connect_tablet");
            _empty.text = _games.Count == 0 ? Localization.T("home.no_games") : "";
            RefreshUi();
        }

        void RefreshUi()
        {
            if (_platform == null) return;
            var ui = _platform.LastUi ?? new UiState();
            var pin = string.IsNullOrEmpty(ui.PairingPin) ? "" : ui.PairingPin;
            _connectHint.text = string.IsNullOrEmpty(ui.ControllerUrl)
                ? ""
                : Localization.T("home.connect_hint", ("url", ui.ControllerUrl), ("pin", pin));
            _pin.text = pin.Length == 6 ? $"{pin.Substring(0, 3)} {pin.Substring(3)}" : pin;
            _tablets.text = Localization.T("home.tablets_connected", ("n", ui.ControllersConnected));
            _tablets.color = ui.ControllersConnected > 0 ? UiKit.Lime : UiKit.Muted;
            RebuildLanguages(ui);
            if (pin != _qrPin && _visible)
            {
                _qrPin = pin;
                StartCoroutine(UiKit.LoadTexture($"{_platform.HttpBase}/api/controller/qr.png?pin={pin}", tex =>
                {
                    _qr.texture = tex;
                    _qr.enabled = tex != null;
                }));
            }
        }

        void RebuildLanguages(UiState ui)
        {
            foreach (var label in _languageLabels) Destroy(label.transform.parent.gameObject);
            _languageLabels.Clear();
            foreach (var language in ui.Languages)
            {
                bool active = language == ui.Language;
                var chip = new GameObject(language, typeof(RectTransform));
                chip.transform.SetParent(_languages, false);
                var element = chip.AddComponent<LayoutElement>();
                element.preferredWidth = 160;
                element.preferredHeight = 60;
                UiKit.Fill((RectTransform)chip.transform, active ? UiKit.Lime : new Color(1, 1, 1, 0.08f));
                var name = Localization.Has($"lang.{language}") ? Localization.T($"lang.{language}") : language.ToUpperInvariant();
                _languageLabels.Add(UiKit.Label(chip.transform, "Text", name, 28, active ? UiKit.Background : UiKit.TextColor,
                    TextAnchor.MiddleCenter, active ? FontStyle.Bold : FontStyle.Normal));
            }
        }

        void RebuildTiles()
        {
            if (_tiles == null) return;
            for (int i = _tiles.childCount - 1; i >= 0; i--) Destroy(_tiles.GetChild(i).gameObject);
            _empty.text = _games.Count == 0 ? Localization.T("home.no_games") : "";
            foreach (var game in _games)
            {
                var tile = new GameObject(game.Id, typeof(RectTransform));
                var rt = (RectTransform)tile.transform;
                rt.SetParent(_tiles, false);
                rt.sizeDelta = new Vector2(720, 470);

                var art = UiKit.Box(rt, "Art", new Vector2(0, 1), Vector2.zero, new Vector2(720, 405));
                UiKit.Fill(art, UiKit.Panel);
                var picture = UiKit.Picture(UiKit.Stretch(art, "Picture"), null);
                if (game.Active) UiKit.Fill(UiKit.Rect(art, "Active", new Vector2(0, 0), new Vector2(1, 0), Vector2.zero, new Vector2(0, 8)), UiKit.Lime);

                var name = Localization.Has($"game.{game.Id}.name") ? Localization.G(game.Id, "name") : game.Name;
                var titleBox = UiKit.Box(art, "Name", new Vector2(0, 0.5f), new Vector2(32, 0), new Vector2(300, 300));
                UiKit.Label(titleBox, "Text", name, 50, Color.white, TextAnchor.MiddleLeft, FontStyle.Bold);
                var descBox = UiKit.Box(rt, "Description", new Vector2(0, 0), Vector2.zero, new Vector2(720, 56));
                UiKit.Label(descBox, "Text", Localization.G(game.Id, "description"), 24, UiKit.Muted, TextAnchor.LowerLeft);

                if (string.IsNullOrEmpty(game.Tile)) continue;
                if (_tileTextures.TryGetValue(game.Tile, out var cached)) { picture.texture = cached; picture.enabled = true; continue; }
                var url = _platform.HttpBase + game.Tile;
                StartCoroutine(UiKit.LoadTexture(url, tex =>
                {
                    if (tex == null || picture == null) return;
                    _tileTextures[game.Tile] = tex;
                    picture.texture = tex;
                    picture.enabled = true;
                }));
            }
        }
    }
}
