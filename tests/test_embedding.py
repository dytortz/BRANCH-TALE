import math

from app.services.embedding import EMBED_DIM, embed


def test_embed_dim_and_norm():
    vec = embed("塔火只能由无名者点燃。")
    assert len(vec) == EMBED_DIM
    assert abs(math.sqrt(sum(v * v for v in vec)) - 1.0) < 1e-6


def test_related_closer_than_unrelated():
    query = embed("塔火 真名 熄灭")
    near = embed("塔火只能由无名者点燃。点燃者一旦说出自己的真名，塔火当场熄灭。")
    far = embed("守塔人颈上挂着一枚铜钥匙，钥匙上的刻字被磨平了。")

    def cosine(a, b):
        return sum(x * y for x, y in zip(a, b))

    assert cosine(query, near) > cosine(query, far)