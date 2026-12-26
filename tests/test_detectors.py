"""Optional tensor tests. No model downloads or CUDA needed."""
import sys
import unittest
from pathlib import Path

try:
    import torch
    import numpy as np
    import cv2
    from PIL import Image
except ImportError:
    torch = None


@unittest.skipUnless(torch is not None, 'requires the .venv-ball dependencies and Pillow')
class DetectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tracking'))
        cls.addClassCleanup(sys.path.pop, 0)

    def test_narrow_components(self):
        from blur import candidates
        heat = np.zeros((10,10),np.float32)
        heat[4,2:4] = [.75,1.]
        heat[8,7] = .8
        points = candidates(heat,.5)
        self.assertAlmostEqual(points[0][0], 2+1/1.75)
        self.assertEqual(points[0][1], 4)
        self.assertEqual(points[1][:2], (7,8))

    def test_scene_boundaries(self):
        from worker import scenes
        cuts = []
        frames = [(i/50, np.full((288,512,3),v,np.uint8))
                  for i,v in enumerate([0,1,2,250,250,0])]
        numbers = [s for s,_,_ in scenes(frames, cuts, 0)]
        self.assertEqual(numbers, [0,0,0,1,1,2])
        self.assertEqual(cuts, [.06,.10])

    def test_inpaint_never_replaces_measured_locations(self):
        from compare_v3 import complete
        coords = [[.5,.5]]*7
        self.assertTrue(np.allclose(complete(coords,{}),coords))

    @unittest.skipUnless(torch is not None and torch.cuda.is_available(), 'requires CUDA')
    def test_window_timing(self):
        from blur import infer as blur_heat
        from compare_v3 import infer as v3_heat
        sample = np.ones((3,4,3),np.uint8)
        for n in (1,2,3,4,7,8,9,14,15,16,17,31):
            source = [(i/50,sample) for i in range(n)]
            for step in (1,3):
                def three(x):
                    return {0:x[:,:3]}
                output = list(blur_heat(three,source,step))
                self.assertEqual([t for t,_ in output],[t for t,_ in source])
            def eight(x):
                return torch.arange(8, device=x.device).reshape(1,8,1,1).expand(len(x),8,1,1)
            output = list(v3_heat(eight,source,sample))
            self.assertEqual([t for t,_ in output],[t for t,_ in source])
            if n>=15:
                p = torch.arange(8).sigmoid().numpy()
                self.assertAlmostEqual(output[7][1].item(),np.average(p,weights=[1,2,3,4,4,3,2,1]),6)
                self.assertAlmostEqual(output[1][1].item(),np.mean(p[:2]),6)
                self.assertAlmostEqual(output[-1][1].item(),p[-1],6)
