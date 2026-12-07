using UnityEngine;

namespace DropShot.Core
{
    /// <summary>
    /// Building blocks every game can use. Art is loaded from Resources when Codex has delivered it,
    /// otherwise grey-box primitives are used so a game is playable before art exists.
    ///
    /// Art convention (see docs/codex-art-pipeline.md):
    ///   shared art : platform/unity/com.dropshot.art/Runtime/Resources/DropShot/&lt;Name&gt;.fbx
    ///   game art   : games/&lt;id&gt;/unity/Runtime/Resources/Games/&lt;id&gt;/&lt;Name&gt;.fbx
    /// </summary>
    public static class SceneKit
    {
        // ITF singles court, metres.
        public const float CourtLength = 23.77f;
        public const float SinglesWidth = 8.23f;
        public const float DoublesWidth = 10.97f;
        public const float NetCenterHeight = 0.914f;

        /// <summary>Load an art prefab/model by Resources path, or null if Codex has not delivered it yet.</summary>
        public static GameObject LoadArt(string resourcesPath) => Resources.Load<GameObject>(resourcesPath);

        public static GameObject InstantiateArtOr(string resourcesPath, PrimitiveType fallback, Transform parent, Color color)
        {
            var prefab = LoadArt(resourcesPath);
            if (prefab != null) return Object.Instantiate(prefab, parent);
            var go = GameObject.CreatePrimitive(fallback);
            go.transform.SetParent(parent, false);
            Tint(go, color);
            return go;
        }

        public static void Tint(GameObject go, Color color)
        {
            var renderer = go.GetComponent<Renderer>();
            if (renderer != null) renderer.material.color = color;
        }

        /// <summary>Unity z of the near (player) baseline: the real player stands there.</summary>
        public static float NearBaselineZ => -RoomSpace.BaselineY;
        public static float NetZ => NearBaselineZ + CourtLength / 2f;

        /// <summary>Grey-box court continuing behind the screen. Returns the root.</summary>
        public static Transform BuildCourt(Transform parent)
        {
            var root = new GameObject("Court").transform;
            root.SetParent(parent, false);

            var art = LoadArt("DropShot/Court");
            if (art != null)
            {
                // Court.fbx pivot is the court centre (the net) on the ground.
                var court = Object.Instantiate(art, root);
                court.transform.localPosition = new Vector3(0f, 0f, NetZ);
                court.transform.localRotation = Quaternion.identity;
                return root;
            }

            var surface = GameObject.CreatePrimitive(PrimitiveType.Cube);
            surface.name = "Surface";
            surface.transform.SetParent(root, false);
            surface.transform.localScale = new Vector3(DoublesWidth + 6f, 0.02f, CourtLength + 12f);
            surface.transform.localPosition = new Vector3(0f, -0.01f, NearBaselineZ + CourtLength / 2f);
            Tint(surface, new Color(0.17f, 0.35f, 0.55f));
            Object.Destroy(surface.GetComponent<Collider>());

            var net = GameObject.CreatePrimitive(PrimitiveType.Cube);
            net.name = "Net";
            net.transform.SetParent(root, false);
            net.transform.localScale = new Vector3(DoublesWidth + 0.9f, NetCenterHeight, 0.03f);
            net.transform.localPosition = new Vector3(0f, NetCenterHeight / 2f, NetZ);
            Tint(net, new Color(0.95f, 0.95f, 0.95f));
            Object.Destroy(net.GetComponent<Collider>());

            AddLine(root, "FarBaseline", new Vector3(0f, 0.001f, NearBaselineZ + CourtLength), new Vector3(SinglesWidth, 0.002f, 0.05f));
            AddLine(root, "LeftSingles", new Vector3(-SinglesWidth / 2f, 0.001f, NetZ), new Vector3(0.05f, 0.002f, CourtLength));
            AddLine(root, "RightSingles", new Vector3(SinglesWidth / 2f, 0.001f, NetZ), new Vector3(0.05f, 0.002f, CourtLength));
            AddLine(root, "FarService", new Vector3(0f, 0.001f, NetZ + 6.40f), new Vector3(SinglesWidth, 0.002f, 0.05f));
            AddLine(root, "CenterService", new Vector3(0f, 0.001f, NetZ + 3.20f), new Vector3(0.05f, 0.002f, 6.40f));
            return root;
        }

        static void AddLine(Transform parent, string name, Vector3 position, Vector3 scale)
        {
            var line = GameObject.CreatePrimitive(PrimitiveType.Cube);
            line.name = name;
            line.transform.SetParent(parent, false);
            line.transform.localPosition = position;
            line.transform.localScale = scale;
            Tint(line, Color.white);
            Object.Destroy(line.GetComponent<Collider>());
        }

        /// <summary>Projector camera with off-axis projection matching the physical screen.</summary>
        public static Camera BuildProjectorCamera(Transform parent)
        {
            var existing = Camera.main;
            if (existing != null) existing.gameObject.SetActive(false); // template scene camera
            var go = new GameObject("ProjectorCamera");
            go.tag = "MainCamera";
            go.transform.SetParent(parent, false);
            var cam = go.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.55f, 0.72f, 0.9f);
            go.AddComponent<ScreenProjection>();
            return cam;
        }

        /// <summary>Spawn the virtual continuation of a real shot at the screen contact point.</summary>
        public static BallFlight SpawnBall(ShotHandoff shot, Transform parent, string artPath = "DropShot/TennisBall")
        {
            bool hasArt = LoadArt(artPath) != null; // art is authored at real scale (1 unit = 1 m)
            var go = InstantiateArtOr(artPath, PrimitiveType.Sphere, parent, new Color(0.85f, 0.95f, 0.2f));
            go.name = $"Ball {shot.ShotId}";
            var collider = go.GetComponent<Collider>();
            if (collider != null) Object.Destroy(collider);
            if (!hasArt) go.transform.localScale = Vector3.one * 0.067f; // primitive sphere is 1 m
            go.transform.position = RoomSpace.ToUnityPoint(shot.ContactRoom);
            var flight = go.AddComponent<BallFlight>();
            flight.ShotId = shot.ShotId;
            flight.Velocity = RoomSpace.ToUnityVelocity(shot.VelocityRoom);
            flight.NetZ = NetZ;
            flight.Gravity = RoomSpace.Room.Gravity;
            flight.DragK = RoomSpace.Room.DragK;
            return flight;
        }

        /// <summary>Court coordinates (x across, y from the near baseline) on the ground -> Unity world.</summary>
        public static Vector3 FromCourt(float x, float y, float height = 0f) => new Vector3(x, height, NearBaselineZ + y);

        /// <summary>Instantiate an art model whose pivot is the court centre (e.g. a game's Environment.fbx).</summary>
        public static GameObject PlaceAtCourtCentre(string resourcesPath, Transform parent)
        {
            var art = LoadArt(resourcesPath);
            if (art == null) return null;
            var go = Object.Instantiate(art, parent);
            go.transform.localPosition = new Vector3(0f, 0f, NetZ);
            go.transform.localRotation = Quaternion.identity;
            return go;
        }

        /// <summary>Unity landing position -> court coordinates (x across from centre, y from the near baseline).</summary>
        public static Vector2 ToCourt(Vector3 unity) => new Vector2(unity.x, unity.z - NearBaselineZ);

        public static bool InSinglesCourtFarHalf(Vector2 court) =>
            Mathf.Abs(court.x) <= SinglesWidth / 2f && court.y >= CourtLength / 2f && court.y <= CourtLength;
    }
}
