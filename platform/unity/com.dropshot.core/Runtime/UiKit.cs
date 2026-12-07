using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.UI;

namespace DropShot.Core
{
    /// <summary>
    /// Small uGUI toolkit for projector screens built from code (no prefabs, so games stay plain C#).
    /// Text uses Windows OS fonts so English, Thai and Chinese all render without shipping font files:
    /// Segoe UI, then Leelawadee UI (Thai), then Microsoft YaHei UI (Chinese).
    /// Layout is authored for 1920x1080 and scales with the projector resolution.
    /// </summary>
    public static class UiKit
    {
        public static readonly Color Background = Hex("#0B0F14");
        public static readonly Color Panel = Hex("#151B23");
        public static readonly Color Line = Hex("#2A3442");
        public static readonly Color TextColor = Hex("#EEF2F6");
        public static readonly Color Muted = Hex("#8A97A8");
        public static readonly Color Lime = Hex("#C6F432");
        public static readonly Color Green = Hex("#2FA84F");
        public static readonly Color Red = Hex("#FF4D5E");
        public static readonly Color Amber = Hex("#FFB020");

        static readonly string[] OsFonts = { "Segoe UI", "Leelawadee UI", "Microsoft YaHei UI", "Microsoft YaHei", "Arial" };
        static Font _font;

        public static Font Font
        {
            get
            {
                if (_font == null)
                {
                    _font = Font.CreateDynamicFontFromOSFont(OsFonts, 48);
                    _font.name = "DropShot OS font";
                }
                return _font;
            }
        }

        public static Color Hex(string hex) => ColorUtility.TryParseHtmlString(hex, out var c) ? c : Color.magenta;

        public static Canvas CreateCanvas(string name, Transform parent, int sortingOrder)
        {
            var go = new GameObject(name, typeof(RectTransform));
            go.transform.SetParent(parent, false);
            var canvas = go.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = sortingOrder;
            var scaler = go.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920, 1080);
            scaler.matchWidthOrHeight = 0.5f;
            return canvas;
        }

        /// <summary>New child RectTransform anchored by (anchorMin, anchorMax) with pixel offsets.</summary>
        public static RectTransform Rect(Transform parent, string name, Vector2 anchorMin, Vector2 anchorMax,
            Vector2 offsetMin = default, Vector2 offsetMax = default)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = (RectTransform)go.transform;
            rt.SetParent(parent, false);
            rt.anchorMin = anchorMin;
            rt.anchorMax = anchorMax;
            rt.offsetMin = offsetMin;
            rt.offsetMax = offsetMax;
            return rt;
        }

        /// <summary>Fixed-size box placed at an anchor point (pivot = anchor).</summary>
        public static RectTransform Box(Transform parent, string name, Vector2 anchor, Vector2 position, Vector2 size)
        {
            var rt = Rect(parent, name, anchor, anchor);
            rt.pivot = anchor;
            rt.anchoredPosition = position;
            rt.sizeDelta = size;
            return rt;
        }

        public static RectTransform Stretch(Transform parent, string name, float margin = 0f) =>
            Rect(parent, name, Vector2.zero, Vector2.one, new Vector2(margin, margin), new Vector2(-margin, -margin));

        public static Image Fill(RectTransform rt, Color color)
        {
            var image = rt.gameObject.AddComponent<Image>();
            image.color = color;
            image.raycastTarget = false;
            return image;
        }

        public static Text Label(Transform parent, string name, string text, int size, Color color,
            TextAnchor align = TextAnchor.UpperLeft, FontStyle style = FontStyle.Normal)
        {
            var rt = Stretch(parent, name);
            var label = rt.gameObject.AddComponent<Text>();
            label.font = Font;
            label.text = text;
            label.fontSize = size;
            label.color = color;
            label.alignment = align;
            label.fontStyle = style;
            label.horizontalOverflow = HorizontalWrapMode.Wrap;
            label.verticalOverflow = VerticalWrapMode.Overflow;
            label.raycastTarget = false;
            label.supportRichText = false;
            return label;
        }

        public static RawImage Picture(RectTransform rt, Texture texture, Color? tint = null)
        {
            var image = rt.gameObject.AddComponent<RawImage>();
            image.texture = texture;
            image.color = tint ?? Color.white;
            image.raycastTarget = false;
            image.enabled = texture != null;
            return image;
        }

        /// <summary>Scale a RawImage's UV rect so the texture covers the rect without distortion (CSS cover).</summary>
        public static void Cover(RawImage image)
        {
            if (image.texture == null) return;
            var rt = image.rectTransform.rect;
            if (rt.width <= 0 || rt.height <= 0) return;
            float texAspect = (float)image.texture.width / image.texture.height;
            float boxAspect = rt.width / rt.height;
            image.uvRect = texAspect > boxAspect
                ? new UnityEngine.Rect((1 - boxAspect / texAspect) / 2, 0, boxAspect / texAspect, 1)
                : new UnityEngine.Rect(0, (1 - texAspect / boxAspect) / 2, 1, texAspect / boxAspect);
        }

        /// <summary>Download an image from the gateway (tiles, pairing QR). Calls back with null on failure.</summary>
        public static IEnumerator LoadTexture(string url, Action<Texture2D> done)
        {
            using (var req = UnityWebRequestTexture.GetTexture(url))
            {
                req.timeout = 5;
                yield return req.SendWebRequest();
                if (req.result != UnityWebRequest.Result.Success)
                {
                    done(null);
                    yield break;
                }
                var texture = DownloadHandlerTexture.GetContent(req);
                texture.wrapMode = TextureWrapMode.Clamp;
                done(texture);
            }
        }
    }
}
