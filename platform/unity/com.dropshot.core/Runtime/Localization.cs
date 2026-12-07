using System;
using System.Collections;
using System.Collections.Generic;
using Newtonsoft.Json;
using UnityEngine;
using UnityEngine.Networking;

namespace DropShot.Core
{
    /// <summary>
    /// UI text in the language the players picked (EN / TH / ZH; default EN). The catalog comes from the
    /// gateway (GET /api/i18n/&lt;lang&gt;: platform/i18n + games/&lt;id&gt;/i18n, game keys prefixed
    /// "game.&lt;id&gt;."), so the projector and the tablet always show the same words.
    /// Never hard-code player-facing text: use Localization.T("key").
    /// </summary>
    public sealed class Localization : MonoBehaviour
    {
        public static Localization Instance { get; private set; }
        public static string Language { get; private set; } = "en";

        /// <summary>Raised on the main thread after a new catalog is in place.</summary>
        public static event Action Changed;

        static Dictionary<string, string> _strings = new Dictionary<string, string>();
        readonly Dictionary<string, Dictionary<string, string>> _cache = new Dictionary<string, Dictionary<string, string>>();
        string _loading;

        void Awake() => Instance = this;

        /// <summary>Text for <paramref name="key"/>; "{name}" placeholders are filled from (name, value) pairs.</summary>
        public static string T(string key, params (string name, object value)[] vars)
        {
            if (!_strings.TryGetValue(key, out var text)) text = key;
            foreach (var (name, value) in vars) text = text.Replace("{" + name + "}", Convert.ToString(value));
            return text;
        }

        /// <summary>Game text: T("game.&lt;gameId&gt;.&lt;key&gt;").</summary>
        public static string G(string gameId, string key, params (string name, object value)[] vars) =>
            T($"game.{gameId}.{key}", vars);

        public static bool Has(string key) => _strings.ContainsKey(key);

        /// <summary>Switch language (no-op if already active). Catalogs are cached per language.</summary>
        public void Use(string language, string httpBase, bool reload = false)
        {
            if (string.IsNullOrEmpty(language)) return;
            if (!reload && language == Language && _strings.Count > 0) return;
            if (!reload && _cache.TryGetValue(language, out var cached))
            {
                Apply(language, cached);
                return;
            }
            if (_loading == language) return;
            StartCoroutine(Load(language, httpBase));
        }

        IEnumerator Load(string language, string httpBase)
        {
            _loading = language;
            using (var req = UnityWebRequest.Get($"{httpBase}/api/i18n/{language}"))
            {
                req.timeout = 5;
                yield return req.SendWebRequest();
                _loading = null;
                if (req.result != UnityWebRequest.Result.Success)
                {
                    Debug.LogWarning($"[DropShot] i18n {language}: {req.error}");
                    yield break;
                }
                var catalog = JsonConvert.DeserializeObject<Dictionary<string, string>>(req.downloadHandler.text);
                _cache[language] = catalog;
                Apply(language, catalog);
            }
        }

        static void Apply(string language, Dictionary<string, string> catalog)
        {
            _strings = catalog;
            Language = language;
            Changed?.Invoke();
        }
    }
}
