"""Phase 8: vec3 helpers and 4x4 matrix math (no display needed)."""

from __future__ import annotations

import math
import random
import unittest
from array import array

from vyrel.gfx3d import matrix as mx
from vyrel.gfx3d import vec3


def close(a, b, tol=1e-9) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b)) and len(a) == len(b)


class TestVec3(unittest.TestCase):
    def test_basic_ops(self) -> None:
        self.assertEqual(vec3.add((1, 2, 3), (4, 5, 6)), (5, 7, 9))
        self.assertEqual(vec3.sub((4, 5, 6), (1, 2, 3)), (3, 3, 3))
        self.assertEqual(vec3.scale((1, 2, 3), 2), (2, 4, 6))
        self.assertEqual(vec3.dot((1, 2, 3), (4, 5, 6)), 32)
        self.assertEqual(vec3.lerp((0, 0, 0), (10, 20, 30), 0.5), (5, 10, 15))

    def test_cross_follows_right_hand_rule(self) -> None:
        self.assertEqual(vec3.cross((1, 0, 0), (0, 1, 0)), (0, 0, 1))
        self.assertEqual(vec3.cross((0, 1, 0), (0, 0, 1)), (1, 0, 0))
        self.assertEqual(vec3.cross((0, 0, 1), (1, 0, 0)), (0, 1, 0))
        self.assertEqual(vec3.cross((0, 1, 0), (1, 0, 0)), (0, 0, -1))

    def test_length_distance_normalize(self) -> None:
        self.assertEqual(vec3.length((3, 4, 0)), 5)
        self.assertEqual(vec3.distance((1, 1, 1), (4, 5, 1)), 5)
        self.assertTrue(close(vec3.normalize((0, 0, 7)), (0, 0, 1)))
        self.assertAlmostEqual(vec3.length(vec3.normalize((1, 2, 3))), 1.0)

    def test_normalize_zero_vector_raises(self) -> None:
        with self.assertRaises(ValueError):
            vec3.normalize((0, 0, 0))


class TestMatrixBasics(unittest.TestCase):
    def test_identity_is_neutral(self) -> None:
        m = mx.compose((1, 2, 3), (0.3, 0.4, 0.5), (2, 3, 4))
        self.assertTrue(close(mx.multiply(mx.identity(), m), m))
        self.assertTrue(close(mx.multiply(m, mx.identity()), m))

    def test_translation_and_scaling(self) -> None:
        self.assertEqual(mx.transform_point(mx.translation(1, 2, 3), (1, 1, 1)),
                         (2, 3, 4))
        self.assertEqual(mx.transform_point(mx.scaling(2, 3, 4), (1, 1, 1)),
                         (2, 3, 4))

    def test_quarter_turn_rotations(self) -> None:
        q = math.pi / 2
        self.assertTrue(close(mx.transform_point(mx.rotation_z(q), (1, 0, 0)), (0, 1, 0)))
        self.assertTrue(close(mx.transform_point(mx.rotation_x(q), (0, 1, 0)), (0, 0, 1)))
        self.assertTrue(close(mx.transform_point(mx.rotation_y(q), (0, 0, 1)), (1, 0, 0)))

    def test_multiply_applies_right_operand_first(self) -> None:
        m = mx.multiply(mx.translation(10, 0, 0), mx.rotation_z(math.pi / 2))
        # rotate (1,0,0) -> (0,1,0), then translate -> (10,1,0)
        self.assertTrue(close(mx.transform_point(m, (1, 0, 0)), (10, 1, 0)))

    def test_euler_order_is_x_then_y_then_z(self) -> None:
        a, b, c = 0.3, 0.7, 1.1
        expected = mx.multiply(mx.rotation_z(c),
                               mx.multiply(mx.rotation_y(b), mx.rotation_x(a)))
        self.assertTrue(close(mx.rotation_euler(a, b, c), expected))

    def test_compose_is_scale_then_rotate_then_translate(self) -> None:
        m = mx.compose((5, 0, 0), (0, 0, math.pi / 2), (2, 1, 1))
        # (1,0,0) -> scale x2 -> (2,0,0) -> rotate 90 about Z -> (0,2,0) -> +5 in x
        self.assertTrue(close(mx.transform_point(m, (1, 0, 0)), (5, 2, 0)))

    def test_transpose(self) -> None:
        m = mx.compose((1, 2, 3), (0.1, 0.2, 0.3), (1, 2, 3))
        self.assertEqual(mx.transpose(mx.transpose(m)), m)
        t = mx.transpose(mx.translation(1, 2, 3))
        self.assertEqual((t[12], t[13], t[14]), (1, 2, 3))

    def test_transform_direction_ignores_translation(self) -> None:
        m = mx.compose((100, 100, 100), (0, 0, math.pi / 2), (1, 1, 1))
        self.assertTrue(close(mx.transform_direction(m, (1, 0, 0)), (0, 1, 0)))


class TestInvert(unittest.TestCase):
    def test_inverse_times_matrix_is_identity(self) -> None:
        for seed in range(5):
            rnd = random.Random(seed)
            m = mx.compose(
                (rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)),
                (rnd.uniform(-3, 3), rnd.uniform(-3, 3), rnd.uniform(-3, 3)),
                (rnd.uniform(.5, 3), rnd.uniform(.5, 3), rnd.uniform(.5, 3)))
            self.assertTrue(close(mx.multiply(m, mx.invert(m)), mx.identity(), 1e-9))
            self.assertTrue(close(mx.multiply(mx.invert(m), m), mx.identity(), 1e-9))

    def test_invert_translation(self) -> None:
        self.assertTrue(close(mx.invert(mx.translation(1, 2, 3)),
                              mx.translation(-1, -2, -3)))

    def test_inverts_a_matrix_that_needs_pivoting(self) -> None:
        m = (0.0, 1.0, 0.0, 0.0,
             1.0, 0.0, 0.0, 0.0,
             0.0, 0.0, 1.0, 0.0,
             0.0, 0.0, 0.0, 1.0)
        self.assertTrue(close(mx.invert(m), m))

    def test_singular_matrix_raises(self) -> None:
        with self.assertRaises(ValueError):
            mx.invert(mx.scaling(0, 1, 1))


class TestLookAtAndPerspective(unittest.TestCase):
    def test_default_view_moves_world_in_front_of_camera(self) -> None:
        v = mx.look_at((0, 0, 5), (0, 0, 0))
        self.assertTrue(close(mx.transform_point(v, (0, 0, 0)), (0, 0, -5)))
        self.assertTrue(close(mx.transform_point(v, (0, 0, 5)), (0, 0, 0)))
        # +X stays to the right, +Y stays up
        self.assertTrue(close(mx.transform_point(v, (1, 2, 0)), (1, 2, -5)))

    def test_view_rotation_part_is_orthonormal(self) -> None:
        v = mx.look_at((3, 4, 5), (-1, 2, 0), (0, 1, 0))
        rows = [v[0:3], v[4:7], v[8:11]]
        for i, a in enumerate(rows):
            for j, b in enumerate(rows):
                self.assertAlmostEqual(vec3.dot(a, b), 1.0 if i == j else 0.0)

    def test_camera_on_the_right_sees_origin_ahead(self) -> None:
        v = mx.look_at((5, 0, 0), (0, 0, 0))
        self.assertTrue(close(mx.transform_point(v, (0, 0, 0)), (0, 0, -5)))
        # the world's -Z direction is on the camera's right-hand side... check +Z left
        x, _, _ = mx.transform_point(v, (0, 0, 1))
        self.assertLess(x, 0)

    def test_same_point_raises(self) -> None:
        with self.assertRaises(ValueError):
            mx.look_at((1, 1, 1), (1, 1, 1))

    def test_looking_straight_down_still_works(self) -> None:
        v = mx.look_at((0, 5, 0), (0, 0, 0), (0, 1, 0))
        self.assertTrue(close(mx.transform_point(v, (0, 0, 0)), (0, 0, -5)))
        rows = [v[0:3], v[4:7], v[8:11]]
        self.assertAlmostEqual(vec3.length(rows[0]), 1.0)

    def test_perspective_maps_near_and_far_to_ndc_range(self) -> None:
        near, far = 0.5, 50.0
        p = mx.perspective(math.radians(60), 1.5, near, far)

        def ndc_z(z: float) -> float:
            clip_z = p[10] * z + p[11]
            clip_w = p[14] * z
            return clip_z / clip_w
        self.assertAlmostEqual(ndc_z(-near), -1.0)
        self.assertAlmostEqual(ndc_z(-far), 1.0)

    def test_perspective_scales_x_by_aspect(self) -> None:
        wide = mx.perspective(math.radians(90), 2.0, 0.1, 10)
        square = mx.perspective(math.radians(90), 1.0, 0.1, 10)
        self.assertAlmostEqual(wide[0] * 2.0, square[0])
        self.assertAlmostEqual(square[0], 1.0)   # tan(45deg) = 1

    def test_perspective_rejects_bad_parameters(self) -> None:
        for args in ((0, 1, .1, 10), (math.pi, 1, .1, 10), (1, 0, .1, 10),
                     (1, 1, 0, 10), (1, 1, 5, 5), (1, 1, 5, 1)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    mx.perspective(*args)


class TestBulkTransforms(unittest.TestCase):
    def points(self, n: int, seed: int = 1) -> array:
        rnd = random.Random(seed)
        return array("f", [rnd.uniform(-10, 10) for _ in range(3 * n)])

    def test_bulk_matches_single_point_math(self) -> None:
        m = mx.compose((1, -2, 3), (0.4, 0.5, 0.6), (1.5, 2, 0.5))
        pts = self.points(50)
        out = mx.transform_points(m, pts)
        self.assertEqual(out.typecode, "f")
        self.assertEqual(len(out), len(pts))
        for i in range(0, len(pts), 3):
            expect = mx.transform_point(m, (pts[i], pts[i + 1], pts[i + 2]))
            self.assertTrue(close(out[i:i + 3], expect, 1e-4))

    def test_bulk_directions_ignore_translation(self) -> None:
        m = mx.compose((50, 50, 50), (0, 0, math.pi / 2), (1, 1, 1))
        out = mx.transform_directions(m, array("f", [1, 0, 0, 0, 1, 0]))
        self.assertTrue(close(out, [0, 1, 0, -1, 0, 0], 1e-6))

    def test_components_returns_python_lists(self) -> None:
        xs, ys, zs = mx.components(mx.translation(1, 2, 3), array("f", [0, 0, 0, 1, 1, 1]))
        self.assertEqual((xs, ys, zs), ([1, 2], [2, 3], [3, 4]))

    def test_empty_buffer(self) -> None:
        out = mx.transform_points(mx.identity(), array("f"))
        self.assertEqual(len(out), 0)

    def test_interleave_round_trip(self) -> None:
        out = mx.interleave([1, 4], [2, 5], [3, 6])
        self.assertEqual(list(out), [1, 2, 3, 4, 5, 6])

    def test_identity_transform_preserves_points(self) -> None:
        pts = self.points(20)
        self.assertEqual(list(mx.transform_points(mx.identity(), pts)), list(pts))


if __name__ == "__main__":
    unittest.main()
