"""Phase 8: meshes, primitives, camera and projection (no display needed)."""

from __future__ import annotations

import math
import unittest
from array import array
from collections import Counter

from vyrel.gfx3d import Camera, Mesh, cube, plane, sphere
from vyrel.gfx3d import matrix as mx
from vyrel.gfx3d import projection


def tri_centroid(mesh: Mesh, t: int, world: bool = True):
    v = mesh.world_vertices() if world else mesh.vertices
    ids = mesh.faces[3 * t:3 * t + 3]
    return tuple(sum(v[i * 3 + k] for i in ids) / 3 for k in range(3))


def normal_at(mesh: Mesh, t: int):
    n = mesh.face_normals()
    return tuple(n[3 * t:3 * t + 3])


class TestMeshConstruction(unittest.TestCase):
    TRI = ([0, 0, 0, 1, 0, 0, 0, 1, 0], [0, 1, 2])

    def test_flat_array_storage(self) -> None:
        m = Mesh(*self.TRI)
        self.assertEqual(m.vertices.typecode, "f")
        self.assertEqual(m.faces.typecode, "I")
        self.assertEqual((m.vertex_count, m.face_count), (3, 1))

    def test_validation(self) -> None:
        bad = [
            ([0, 0], [0, 0, 0]),                        # not triples
            ([0, 0, 0, 1, 1, 1], [0, 1]),               # not triangles
            ([0, 0, 0], [0, 0, 1]),                     # index out of range
            ([0, float("nan"), 0], []),                 # not finite
            ([], []),                                   # no vertices
            ([0, float("inf"), 0], []),
        ]
        for v, f in bad:
            with self.subTest(v=v, f=f):
                with self.assertRaises(ValueError):
                    Mesh(v, f)
        with self.assertRaises(ValueError):
            Mesh([0, 0, 0, 1, 1, 1], [], edges=[0])          # odd edge data
        with self.assertRaises(ValueError):
            Mesh([0, 0, 0, 1, 1, 1], [], edges=[0, 5])       # edge out of range

    def test_error_message_names_the_bad_vertex(self) -> None:
        with self.assertRaises(ValueError) as cm:
            Mesh([0, 0, 0], [0, 0, 4])
        self.assertIn("vertex 4", str(cm.exception))

    def test_from_lists(self) -> None:
        m = Mesh.from_lists([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]],
                            [[0, 1]], name="tri")
        self.assertEqual((m.vertex_count, m.face_count, m.edge_count), (3, 1, 1))
        self.assertIn("tri", str(m))
        for args in (([[0, 0]], []), ([[0, 0, 0]], [[0, 0]]),
                     ([[0, 0, 0]], [], [[0]])):
            with self.assertRaises(ValueError):
                Mesh.from_lists(*args)

    def test_str(self) -> None:
        self.assertEqual(str(cube()), "<cube: 8 vertices, 12 triangles>")


class TestMeshTransforms(unittest.TestCase):
    def test_default_transform_is_identity_and_shares_buffer(self) -> None:
        m = cube(2)
        self.assertTrue(m.is_identity_transform())
        self.assertIs(m.world_vertices(), m.vertices)

    def test_position(self) -> None:
        m = cube(2)
        m.set_position(10, 0, 0)
        xs = m.world_vertices()[0::3]
        self.assertAlmostEqual(min(xs), 9)
        self.assertAlmostEqual(max(xs), 11)

    def test_rotation_quarter_turn_about_y(self) -> None:
        m = cube(2)
        m.set_rotation(0, math.pi / 2, 0)
        w = m.world_vertices()
        # local vertex 0 is (-1, -1, -1) -> (-1, -1, 1)
        for got, want in zip(w[0:3], (-1, -1, 1)):
            self.assertAlmostEqual(got, want, places=5)

    def test_scale_uniform_and_per_axis(self) -> None:
        m = cube(2)
        m.set_scale(3)
        lo, hi = m.bounding_box()
        self.assertAlmostEqual(hi[0] - lo[0], 6, places=5)
        m.set_scale(1, 2, 3)
        lo, hi = m.bounding_box()
        self.assertAlmostEqual(hi[0] - lo[0], 2, places=5)
        self.assertAlmostEqual(hi[1] - lo[1], 4, places=5)
        self.assertAlmostEqual(hi[2] - lo[2], 6, places=5)
        with self.assertRaises(ValueError):
            m.set_scale(1, 2)

    def test_translate_and_rotate_accumulate(self) -> None:
        m = cube()
        m.translate(1, 0, 0)
        m.translate(1, 2, 0)
        self.assertEqual(m.position, (2, 2, 0))
        m.rotate(0.1, 0, 0)
        m.rotate(0.1, 0.2, 0)
        self.assertAlmostEqual(m.rotation[0], 0.2)
        self.assertAlmostEqual(m.rotation[1], 0.2)

    def test_world_cache_follows_changes(self) -> None:
        m = cube(2)
        m.set_position(1, 0, 0)
        first = m.world_vertices()
        self.assertIs(m.world_vertices(), first)          # cached
        m.set_position(2, 0, 0)
        second = m.world_vertices()
        self.assertIsNot(second, first)
        self.assertAlmostEqual(min(second[0::3]), 1)

    def test_local_vertices_never_drift(self) -> None:
        m = cube(2)
        before = list(m.vertices)
        for _ in range(1000):
            m.rotate(0.013, 0.021, 0.007)
            m.world_vertices()
        self.assertEqual(list(m.vertices), before)

    def test_invalid_numbers_rejected(self) -> None:
        m = cube()
        for call in (lambda: m.set_position(float("nan"), 0, 0),
                     lambda: m.set_rotation(0, float("inf"), 0),
                     lambda: m.translate("a", 0, 0),
                     lambda: m.set_scale(True, 1, 1)):
            with self.assertRaises(ValueError):
                call()

    def test_copy_is_independent(self) -> None:
        a = cube(2)
        a.set_position(1, 2, 3)
        b = a.copy()
        b.set_position(9, 9, 9)
        self.assertEqual(a.position, (1, 2, 3))
        b.vertices[0] = 123.0
        self.assertNotEqual(a.vertices[0], 123.0)
        self.assertEqual(b.color, a.color)

    def test_bounding_box_local_and_world(self) -> None:
        m = cube(2)
        self.assertEqual(m.bounding_box(), ((-1, -1, -1), (1, 1, 1)))
        m.set_position(5, 0, 0)
        self.assertEqual(m.bounding_box()[0][0], 4)
        self.assertEqual(m.bounding_box(world=False)[0][0], -1)


class TestNormalsAndEdges(unittest.TestCase):
    def assert_outward(self, mesh: Mesh, center=(0, 0, 0)) -> None:
        for t in range(mesh.face_count):
            n = normal_at(mesh, t)
            c = tri_centroid(mesh, t)
            rel = tuple(c[k] - center[k] for k in range(3))
            self.assertGreater(sum(n[k] * rel[k] for k in range(3)), 0,
                               f"triangle {t} faces inward")
            self.assertAlmostEqual(math.sqrt(sum(x * x for x in n)), 1.0, places=5)

    def test_cube_normals_point_outward(self) -> None:
        self.assert_outward(cube(2))

    def test_sphere_normals_point_outward(self) -> None:
        for detail in (3, 4, 8, 12, 25):
            with self.subTest(detail=detail):
                self.assert_outward(sphere(2.0, detail))

    def test_normals_stay_outward_after_transform(self) -> None:
        m = cube(2)
        m.set_scale(2, 0.5, 3)
        m.set_rotation(0.4, 1.1, -0.3)
        m.set_position(5, -2, 7)
        self.assert_outward(m, center=(5, -2, 7))

    def test_plane_faces_up(self) -> None:
        p = plane(4, 6, 3)
        for t in range(p.face_count):
            n = normal_at(p, t)
            self.assertAlmostEqual(n[1], 1.0, places=5)

    def test_degenerate_triangle_gives_zero_normal(self) -> None:
        m = Mesh([0, 0, 0, 1, 0, 0, 2, 0, 0], [0, 1, 2])
        self.assertEqual(tuple(m.face_normals()), (0, 0, 0))

    def test_cube_has_its_twelve_real_edges(self) -> None:
        c = cube()
        self.assertEqual(c.edge_count, 12)
        # no diagonals: every edge joins vertices that differ in exactly one axis
        e = c.edge_pairs()
        for k in range(0, len(e), 2):
            a = c.vertices[e[k] * 3:e[k] * 3 + 3]
            b = c.vertices[e[k + 1] * 3:e[k + 1] * 3 + 3]
            self.assertEqual(sum(1 for i in range(3) if a[i] != b[i]), 1)

    def test_derived_edges_are_unique(self) -> None:
        m = Mesh([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0], [0, 1, 2, 0, 2, 3])
        self.assertEqual(m.edge_count, 5)           # shared diagonal counted once
        pairs = {(m.edge_pairs()[i], m.edge_pairs()[i + 1])
                 for i in range(0, 10, 2)}
        self.assertEqual(len(pairs), 5)

    def test_closed_surfaces_are_watertight(self) -> None:
        """Every edge of a cube/sphere borders exactly two triangles."""
        for mesh in (cube(), sphere(1, 5), sphere(1, 12)):
            with self.subTest(mesh=str(mesh)):
                uses = Counter()
                f = mesh.faces
                for i in range(0, len(f), 3):
                    for a, b in ((f[i], f[i + 1]), (f[i + 1], f[i + 2]),
                                 (f[i + 2], f[i])):
                        uses[(min(a, b), max(a, b))] += 1
                self.assertEqual(set(uses.values()), {2})

    def test_sphere_explicit_edges_match_triangle_edges(self) -> None:
        s = sphere(1, 8)
        derived = Mesh(s.vertices, s.faces).edge_pairs()
        self.assertGreaterEqual(len(derived), len(s.edge_pairs()))
        explicit = {(min(s.edge_pairs()[i], s.edge_pairs()[i + 1]),
                     max(s.edge_pairs()[i], s.edge_pairs()[i + 1]))
                    for i in range(0, len(s.edge_pairs()), 2)}
        tri_edges = {(derived[i], derived[i + 1]) for i in range(0, len(derived), 2)}
        self.assertTrue(explicit <= tri_edges)
        self.assertEqual(len(explicit) * 2, len(s.edge_pairs()))   # no duplicates


class TestPrimitives(unittest.TestCase):
    def test_cube_counts_and_size(self) -> None:
        c = cube(3)
        self.assertEqual((c.vertex_count, c.face_count), (8, 12))
        self.assertEqual(c.bounding_box(), ((-1.5, -1.5, -1.5), (1.5, 1.5, 1.5)))

    def test_sphere_counts_and_radius(self) -> None:
        s = sphere(2.5, 12)
        self.assertEqual((s.vertex_count, s.face_count), (62, 120))
        v = s.vertices
        for i in range(0, len(v), 3):
            self.assertAlmostEqual(math.sqrt(v[i] ** 2 + v[i + 1] ** 2 + v[i + 2] ** 2),
                                   2.5, places=5)
        self.assertEqual(s.edge_count, 132)

    def test_sphere_poles(self) -> None:
        s = sphere(1, 6)
        self.assertEqual(tuple(s.vertices[0:3]), (0, 1, 0))
        self.assertEqual(tuple(s.vertices[-3:]), (0, -1, 0))

    def test_plane_counts_and_extent(self) -> None:
        p = plane(4, 2, 4)
        self.assertEqual((p.vertex_count, p.face_count), (25, 32))
        self.assertEqual(p.bounding_box(), ((-2, 0, -1), (2, 0, 1)))
        self.assertEqual(p.edge_count, 40)

    def test_default_arguments(self) -> None:
        self.assertEqual(cube().bounding_box()[1], (0.5, 0.5, 0.5))
        self.assertEqual(sphere().vertex_count, 62)
        self.assertEqual(plane().face_count, 2)

    def test_invalid_arguments(self) -> None:
        for call in (lambda: cube(0), lambda: cube(-1), lambda: cube(float("nan")),
                     lambda: cube(True), lambda: cube("2"),
                     lambda: sphere(0), lambda: sphere(1, 2), lambda: sphere(1, 129),
                     lambda: sphere(1, 5.5), lambda: plane(0, 1), lambda: plane(1, -1),
                     lambda: plane(1, 1, 0), lambda: plane(1, 1, 129)):
            with self.assertRaises(ValueError):
                call()

    def test_tiny_and_large_details_work(self) -> None:
        # 3 segments -> 2 rings (just the two pole caps, 3 triangles each)
        self.assertEqual(sphere(1, 3).face_count, 6)
        # 64 segments -> 32 rings: 2 caps of 64 + 30 bands of 128 triangles
        self.assertEqual(sphere(1, 64).face_count, 2 * 64 + 30 * 128)


class TestCamera(unittest.TestCase):
    def test_defaults(self) -> None:
        c = Camera()
        self.assertEqual((c.position, c.target), ((0, 0, 5), (0, 0, 0)))
        self.assertAlmostEqual(math.degrees(c.fov), 60)
        self.assertEqual(c.forward(), (0, 0, -1))

    def test_setters_validate(self) -> None:
        c = Camera()
        c.set_position(1, 2, 3)
        c.look_at(4, 5, 6)
        self.assertEqual((c.position, c.target), ((1, 2, 3), (4, 5, 6)))
        for bad in (0, math.pi, -1, "a", float("nan"), True):
            with self.assertRaises(ValueError):
                c.set_fov(bad)
        with self.assertRaises(ValueError):
            c.set_position(float("inf"), 0, 0)

    def test_move_pans_position_and_target(self) -> None:
        c = Camera(0, 0, 5)
        c.move(1, 2, 3)
        self.assertEqual((c.position, c.target), ((1, 2, 8), (1, 2, 3)))

    def test_orbit(self) -> None:
        c = Camera(0, 0, 5)
        c.orbit(0, 0)
        for got, want in zip(c.position, (0, 0, 5)):
            self.assertAlmostEqual(got, want)
        c.orbit(math.pi / 2, 0)
        for got, want in zip(c.position, (5, 0, 0)):
            self.assertAlmostEqual(got, want)
        c.orbit(0, math.pi / 6, distance=10)
        self.assertAlmostEqual(math.sqrt(sum(x * x for x in c.position)), 10)
        self.assertAlmostEqual(c.position[1], 5)

    def test_orbit_clamps_pitch_and_validates(self) -> None:
        c = Camera(0, 0, 5)
        c.orbit(0, math.pi)             # straight up requested
        self.assertLess(c.position[1], 5)           # clamped below 90 degrees
        self.assertAlmostEqual(math.sqrt(sum(x * x for x in c.position)), 5)
        c.view_matrix()                  # must not raise
        for bad in (0, -3, float("nan")):
            with self.assertRaises(ValueError):
                c.orbit(0, 0, bad)

    def test_orbit_around_a_moved_target(self) -> None:
        c = Camera(0, 0, 5)
        c.look_at(10, 0, 0)
        c.orbit(0, 0, 2)
        self.assertEqual(c.position[0], 10)
        self.assertAlmostEqual(c.position[2], 2)

    def test_view_projection_is_product(self) -> None:
        c = Camera(1, 2, 3)
        c.look_at(0, 0, 0)
        expected = mx.multiply(c.projection_matrix(1.5), c.view_matrix())
        self.assertEqual(c.view_projection(1.5), expected)


class TestProjection(unittest.TestCase):
    W, H = 640, 480

    def test_origin_projects_to_screen_center(self) -> None:
        sx, sy, depth = Camera(0, 0, 5).project_point((0, 0, 0), self.W, self.H)
        self.assertAlmostEqual(sx, 320)
        self.assertAlmostEqual(sy, 240)
        self.assertAlmostEqual(depth, 5)

    def test_screen_axes_follow_2d_convention(self) -> None:
        cam = Camera(0, 0, 5)
        c = cam.project_point((0, 0, 0), self.W, self.H)
        right = cam.project_point((1, 0, 0), self.W, self.H)
        up = cam.project_point((0, 1, 0), self.W, self.H)
        self.assertGreater(right[0], c[0])        # +X -> larger screen x
        self.assertAlmostEqual(right[1], c[1])
        self.assertLess(up[1], c[1])              # +Y -> smaller screen y (down is +)
        self.assertAlmostEqual(up[0], c[0])

    def test_symmetry(self) -> None:
        cam = Camera(0, 0, 5)
        l = cam.project_point((-1, 0, 0), self.W, self.H)
        r = cam.project_point((1, 0, 0), self.W, self.H)
        self.assertAlmostEqual(l[0] + r[0], self.W)

    def test_nearer_objects_look_bigger(self) -> None:
        cam = Camera(0, 0, 10)
        near = cam.project_point((1, 0, 5), self.W, self.H)
        far = cam.project_point((1, 0, -5), self.W, self.H)
        self.assertGreater(near[0] - 320, far[0] - 320)
        self.assertLess(near[2], far[2])

    def test_known_value(self) -> None:
        # fov 90 -> f = 1; x = 1 at depth 5 => ndc = 0.2 (aspect 1)
        cam = Camera(0, 0, 5)
        cam.set_fov(math.pi / 2)
        sx, sy, _ = cam.project_point((1, 0, 0), 100, 100)
        self.assertAlmostEqual(sx, (0.2 + 1) * 50)
        self.assertAlmostEqual(sy, 50)

    def test_wide_screen_aspect_keeps_vertical_scale(self) -> None:
        cam = Camera(0, 0, 5)
        a = cam.project_point((0, 1, 0), 400, 400)
        b = cam.project_point((0, 1, 0), 800, 400)
        self.assertAlmostEqual(a[1], b[1])

    def test_points_behind_camera_are_none(self) -> None:
        cam = Camera(0, 0, 5)
        self.assertIsNone(cam.project_point((0, 0, 10), self.W, self.H))
        self.assertIsNone(cam.project_point((0, 0, 5), self.W, self.H))
        self.assertIsNone(cam.project_point((0, 0, 4.95), self.W, self.H))  # < near
        self.assertIsNotNone(cam.project_point((0, 0, 4.8), self.W, self.H))

    def test_bad_screen_size_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Camera().project_point((0, 0, 0), 0, 480)

    def test_project_points_matches_project_point(self) -> None:
        cam = Camera(3, 2, 6)
        cam.look_at(0, 0, 0)
        pts = [(0, 0, 0), (1, 1, 1), (-2, 3, 0.5), (0, 0, 30)]
        flat = array("f", [c for p in pts for c in p])
        xs, ys, ds, vis = projection.project_points(cam, flat, self.W, self.H)
        for i, p in enumerate(pts):
            single = cam.project_point(p, self.W, self.H)
            if single is None:
                self.assertFalse(vis[i])
            else:
                self.assertTrue(vis[i])
                self.assertAlmostEqual(xs[i], single[0], places=3)
                self.assertAlmostEqual(ys[i], single[1], places=3)
                self.assertAlmostEqual(ds[i], single[2], places=3)

    def test_cube_wireframe_is_twelve_symmetric_segments(self) -> None:
        cam = Camera(0, 0, 6)
        c = cube(2)
        segs = cam.project_edges(c.world_vertices(), c.edge_pairs(), self.W, self.H)
        self.assertEqual(len(segs), 12)
        xs = [s[i] for s in segs for i in (0, 2)]
        ys = [s[i] for s in segs for i in (1, 3)]
        self.assertAlmostEqual(min(xs) + max(xs), self.W)
        self.assertAlmostEqual(min(ys) + max(ys), self.H)
        for x in xs:
            self.assertTrue(0 < x < self.W)

    def test_object_behind_camera_draws_nothing(self) -> None:
        cam = Camera(0, 0, 5)
        c = cube(2)
        c.set_position(0, 0, 20)
        self.assertEqual(cam.project_edges(c.world_vertices(), c.edge_pairs(),
                                           self.W, self.H), [])

    def test_edge_crossing_near_plane_is_clipped_not_dropped(self) -> None:
        cam = Camera(0, 0, 5)           # near plane at z = 4.9
        verts = array("f", [0, 0, 0,  10, 0, 10])    # second point is behind camera
        segs = cam.project_edges(verts, array("I", [0, 1]), self.W, self.H)
        self.assertEqual(len(segs), 1)
        x1, y1, x2, y2 = segs[0]
        self.assertAlmostEqual(x1, 320)
        for v in (x1, y1, x2, y2):
            self.assertTrue(math.isfinite(v))
        self.assertGreater(x2, self.W)            # runs off the right edge
        self.assertAlmostEqual(y2, 240)           # still on the horizon line

    def test_clipped_endpoint_lies_exactly_on_the_near_plane(self) -> None:
        cam = Camera(0, 0, 5)
        a, b = (1.0, 0.0, 0.0), (1.0, 0.0, 10.0)      # a ahead, b behind
        seg = cam.project_edges(array("f", [*a, *b]), array("I", [0, 1]),
                                self.W, self.H)[0]
        # at the near plane, world point is (1, 0, 5 - near); project it directly
        near_pt = cam.project_point((1.0, 0.0, 5.0 - cam.near - 1e-9), self.W, self.H)
        self.assertAlmostEqual(seg[2], near_pt[0], places=3)

    def test_far_plane_culls_distant_segments(self) -> None:
        cam = Camera(0, 0, 5)
        verts = array("f", [0, 0, -500, 1, 0, -500])
        self.assertEqual(cam.project_edges(verts, array("I", [0, 1]), 100, 100), [])

    def test_sphere_wireframe_fully_visible(self) -> None:
        cam = Camera(0, 0, 6)
        s = sphere(1, 12)
        segs = cam.project_edges(s.world_vertices(), s.edge_pairs(), self.W, self.H)
        self.assertEqual(len(segs), s.edge_count)

    def test_moving_a_mesh_moves_its_projection(self) -> None:
        cam = Camera(0, 0, 6)
        c = cube(2)
        c.set_position(1, 0, 0)
        segs = cam.project_edges(c.world_vertices(), c.edge_pairs(), self.W, self.H)
        xs = [s[i] for s in segs for i in (0, 2)]
        self.assertGreater(min(xs) + max(xs), self.W)


if __name__ == "__main__":
    unittest.main()
