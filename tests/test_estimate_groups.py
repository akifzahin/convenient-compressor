"""The savings guess tests heavy, medium and light videos separately."""
from compressor.estimate import plan_samples, video_group

GB = 1024 ** 3


def _videos(n, size, tag):
    return [{"path": "%s%d" % (tag, i), "size": size} for i in range(n)]


def test_groups_follow_data_per_second():
    assert video_group(3 * GB, 600) == "heavy"
    assert video_group(GB, 2000) == "medium"
    assert video_group(GB // 10, 600) == "light"


def test_many_small_light_videos_do_not_crowd_out_the_big_heavy_ones():
    heavy = _videos(8, 2 * GB, "h")
    plan = plan_samples({"heavy": heavy, "medium": [], "light": _videos(200, GB // 10, "l")})
    assert set(plan) == {"heavy", "light"}
    assert len(plan["heavy"][0]) >= 2 and len(plan["light"][0]) >= 1
    assert sum(len(p) for p, _ in plan.values()) == 6


def test_picks_are_never_repeated():
    plan = plan_samples({"heavy": _videos(1, 20 * GB, "big") + _videos(3, GB // 10, "s")})
    picks, spares = plan["heavy"]
    paths = [v["path"] for v in picks + spares]
    assert len(paths) == len(set(paths)) == 4
