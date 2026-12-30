// Builds the simple shapes of Resources/LinchangShapes.json, which stand in for a thing until its model is made. sim/shapes.js does the same in the simulator.
using System;
using System.Collections.Generic;
using UnityEngine;

namespace Linchang
{
    public static class LinchangShapes
    {
        [Serializable] class Part { public string block = ""; public float[] at, size, turn; public int tone; }
        [Serializable] class Shape { public string name = ""; public List<Part> parts = new List<Part>(); }
        [Serializable] class All { public List<Shape> shapes = new List<Shape>(); }
        static Dictionary<string, Shape> known; static Mesh cone, ring;

        /// An object one unit high with its foot at the origin, pointing to +Z, or null for a name that is not known.
        public static GameObject Build(string name, Color own, Func<Color, Material> material)
        {
            if (known == null) { known = new Dictionary<string, Shape>(); var text = Resources.Load<TextAsset>("LinchangShapes"); if (text) foreach (var s in JsonUtility.FromJson<All>(text.text).shapes) known[s.name] = s; }
            if (string.IsNullOrEmpty(name) || !known.TryGetValue(name, out var shape)) return null;
            var dark = own * 0.62f; dark.a = 1; var tones = new[] { own, dark, new Color(0.2f, 0.2f, 0.24f), Color.Lerp(own, Color.white, 0.75f), new Color(0.79f, 0.8f, 0.83f), new Color(0.91f, 0.72f, 0.29f) }; var mats = new Material[tones.Length]; var root = new GameObject("shape_" + name);
            foreach (var p in shape.parts)
            {
                GameObject g; Vector3 size = new Vector3(p.size[0], p.size[1], p.size[2]);
                if (p.block == "cone" || p.block == "ring") { g = new GameObject(p.block); g.AddComponent<MeshFilter>().sharedMesh = p.block == "cone" ? Cone() : Ring(); g.AddComponent<MeshRenderer>(); if (p.block == "ring") size = new Vector3(p.size[0], p.size[2], p.size[1] / 0.16f); }
                else { g = GameObject.CreatePrimitive(p.block == "cube" ? PrimitiveType.Cube : p.block == "tube" ? PrimitiveType.Cylinder : p.block == "pill" ? PrimitiveType.Capsule : PrimitiveType.Sphere); var c = g.GetComponent<Collider>(); if (c) UnityEngine.Object.Destroy(c); if (p.block == "tube" || p.block == "pill") size.y /= 2f; }
                // The file has -z in front, as the simulator does. Unity has +z in front, so places and turns are mirrored.
                g.transform.SetParent(root.transform, false); g.transform.localPosition = new Vector3(p.at[0], p.at[1], -p.at[2]); g.transform.localScale = size; g.transform.localRotation = Quaternion.Euler(-p.turn[0], -p.turn[1], p.turn[2]);
                if (mats[p.tone] == null) mats[p.tone] = material(tones[p.tone]); g.GetComponent<Renderer>().sharedMaterial = mats[p.tone];
            }
            return root;
        }
        /// Makes it as large as size at its largest side and stands it on its parent's origin. Call it before it gets a parent.
        public static void Fit(GameObject g, float size)
        {
            g.transform.position = Vector3.zero; g.transform.rotation = Quaternion.identity; g.transform.localScale = Vector3.one; Bounds? all = null; foreach (var r in g.GetComponentsInChildren<Renderer>()) if (all == null) all = r.bounds; else { var x = all.Value; x.Encapsulate(r.bounds); all = x; }
            var b = all ?? new Bounds(Vector3.zero, Vector3.one); float k = size / Mathf.Max(0.001f, Mathf.Max(b.size.x, b.size.y, b.size.z)); g.transform.localScale = Vector3.one * k; g.transform.localPosition = new Vector3(-b.center.x, -b.min.y, -b.center.z) * k;
        }
        // Unity has no cone and no ring of its own. Both are one unit across; the cone is one unit high around its middle.
        static Mesh Cone()
        {
            if (cone) return cone; const int n = 24; var v = new List<Vector3>(); var t = new List<int>();
            for (int i = 0; i <= n; i++) { float a = i * Mathf.PI * 2 / n; v.Add(new Vector3(Mathf.Cos(a) * 0.5f, -0.5f, Mathf.Sin(a) * 0.5f)); v.Add(new Vector3(0, 0.5f, 0)); } for (int i = 0; i < n; i++) t.AddRange(new[] { i * 2, i * 2 + 1, i * 2 + 2 });
            int c = v.Count; v.Add(new Vector3(0, -0.5f, 0)); for (int i = 0; i <= n; i++) { float a = i * Mathf.PI * 2 / n; v.Add(new Vector3(Mathf.Cos(a) * 0.5f, -0.5f, Mathf.Sin(a) * 0.5f)); } for (int i = 0; i < n; i++) t.AddRange(new[] { c, c + 1 + i, c + 2 + i }); return cone = Done("linchang_cone", v, t);
        }
        static Mesh Ring()
        {
            if (ring) return ring; const int n = 28, m = 10; var v = new List<Vector3>(); var t = new List<int>();
            for (int i = 0; i <= n; i++) for (int k = 0; k <= m; k++) { float a = i * Mathf.PI * 2 / n, b = k * Mathf.PI * 2 / m, r = 0.42f + 0.08f * Mathf.Cos(b); v.Add(new Vector3(Mathf.Cos(a) * r, Mathf.Sin(a) * r, Mathf.Sin(b) * 0.08f)); }
            for (int i = 0; i < n; i++) for (int k = 0; k < m; k++) { int a = i * (m + 1) + k, b = a + m + 1; t.AddRange(new[] { a, a + 1, b, a + 1, b + 1, b }); } return ring = Done("linchang_ring", v, t);
        }
        static Mesh Done(string name, List<Vector3> v, List<int> t) { var m = new Mesh { name = name }; m.SetVertices(v); m.SetTriangles(t, 0); m.RecalculateNormals(); m.RecalculateBounds(); return m; }
    }
}
