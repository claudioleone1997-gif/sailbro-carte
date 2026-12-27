import numpy as np
import volo as V

def test_dew_point_e_ceiling():
    assert abs(V.dew_point(np.array(20.), np.array(100.)) - 20) < 0.01
    assert abs(V.dew_point(np.array(20.), np.array(50.)) - 9.3) < 0.2
    c = V.ceiling(np.array([80., 10., 10.]), np.array([0., 80., 0.]), np.array([10., 10., 10.]), np.array([8., 8., 8.]))
    assert list(c) == [800, 8000, 10000]

def test_ghiaccio_e_turbolenza():
    assert list(V.icing(np.array([-5., -5., -5., 5.]), np.array([70., 85., 99., 99.]))) == [0, 1, 3, 0]
    z = (np.zeros(1), np.zeros(1))
    calm = V.turbulence({850: z, 700: z, 500: z}, np.array([30.]), np.array([20.]))
    assert calm[0] == 0
    shear = V.turbulence({850: z, 700: (np.array([50.]), np.zeros(1)), 500: (np.array([50.]), np.zeros(1))}, np.array([10.]), np.array([10.]))
    assert shear[0] == 3  # 50 kt in 5.000 ft = 10 kt ogni 1.000 ft
    assert V.turbulence({850: z, 700: z, 500: z}, np.array([50.]), np.array([20.]))[0] == 2

def test_turbolenza_per_quota():
    z = (np.zeros(1), np.zeros(1)); f = lambda x: (np.array([x]), np.zeros(1))
    t = V.turbulence_at({925: z, 850: f(12.), 700: f(12.), 500: f(12.)}, np.array([10.]), np.array([10.]))
    # 12 kt tra 925 e 850 hPa (2.300 ft): 5,2 kt ogni 1.000 ft → leggera, sotto e sopra quello strato; più in alto nulla
    assert [t[p][0] for p in (925, 850, 700, 500)] == [1, 1, 0, 0]
