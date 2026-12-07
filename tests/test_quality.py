from app.services import quality

CLEAN = (
    "雪落在铁门上，他把灯举高了一点，灯芯是干的。"
    "石阶结了一层薄冰，他数到一百一十三级，停住了。"
    "海在下面响，像有人在很远的地方推一扇门。"
    "他伸手去摸口袋里的火石，指尖碰到一枚铜钥匙。"
    "钥匙上的字被磨平了，摸着却还像一个人的名字。"
    "他张了张嘴，什么声音也没有出来。"
    "风从门缝里挤进去，屋里的火苗歪了一下。"
    "他低下头，把灯放在最下面一级台阶上，坐着没动。"
    "雪很快落满了灯罩，光从雪底下透出来，很暗。"
    "远处传来一声汽笛，像是船在雾里找岸。"
    "他想起七年前的那个冬夜，塔火也是这样亮着。"
    "他站起来，拍了拍膝盖上的雪，往塔上走。"
)

LOOP = "他说，你藏着的呢。退了热就不烧。" * 15


def test_clean_text_not_degenerate():
    metrics = quality.loop_metrics(CLEAN)
    assert metrics["max_sentence_repeat"] <= 2
    assert not quality.is_degenerate(metrics)


def test_loop_text_is_degenerate():
    metrics = quality.loop_metrics(LOOP)
    assert metrics["max_sentence_repeat"] >= 10
    assert quality.is_degenerate(metrics)
