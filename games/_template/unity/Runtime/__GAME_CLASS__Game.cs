using System.Collections.Generic;
using DropShot.Core;
using UnityEngine;

namespace DropShot.Games
{
    /// <summary>
    /// __GAME_NAME__ - Unity side. Starts as a grey-box: court + projector camera + ball continuation,
    /// reporting landing in/out. Replace OnShot/OnLanded with the real game. Art loads from
    /// Resources/Games/__GAME_ID__/ (Codex) or falls back to shared art / primitives.
    /// </summary>
    [DropShotGame("__GAME_ID__")]
    public sealed class __GAME_CLASS__Game : DropShotGameBase
    {
        Transform _world;

        protected override void OnActivated()
        {
            _world = new GameObject("World").transform;
            _world.SetParent(transform, false);
            SceneKit.BuildCourt(_world);
            SceneKit.BuildProjectorCamera(_world);
            var sun = new GameObject("Sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.transform.SetParent(_world, false);
            sun.transform.rotation = Quaternion.Euler(50f, -30f, 0f);
        }

        protected override void OnShot(ShotHandoff shot)
        {
            var ball = SceneKit.SpawnBall(shot, _world);
            ball.FirstBounce += (b, landing) => OnLanded(shot, landing);
            ball.HitNet += (b, at) => Report(shot, "net", null, 0);
        }

        void OnLanded(ShotHandoff shot, Vector3 landingUnity)
        {
            var court = SceneKit.ToCourt(landingUnity);
            bool inside = SceneKit.InSinglesCourtFarHalf(court);
            Report(shot, inside ? "in" : "out", new[] { court.x, court.y }, inside ? 1 : 0);
        }

        void Report(ShotHandoff shot, string result, float[] landing, int scoreDelta)
        {
            _ = PublishResult(new GameShotResult
            {
                ShotId = shot.ShotId,
                LandingM = landing,
                Result = result,
                ScoreDelta = scoreDelta,
                Details = new Dictionary<string, object> { { "speed_kph", shot.SpeedKph }, { "impact_kind", shot.ImpactKind } },
            });
        }
    }
}
