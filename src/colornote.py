import warnings
import numpy as np

warnings.filterwarnings('ignore', module='colour')  # optional-plot warnings only
import colour  # noqa: E402

NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
WHITE = np.array([0.3127, 0.3290])

_cmfs = colour.MSDS_CMFS['CIE 1931 2 Degree Standard Observer'].copy().align(
    colour.SpectralShape(380, 700, 1))
_wl = _cmfs.wavelengths
_xyz = _cmfs.values
_xy = _xyz[:, :2] / _xyz.sum(axis=1, keepdims=True)
_ang = np.unwrap(np.arctan2(_xy[:, 1] - WHITE[1], _xy[:, 0] - WHITE[0]))


def srgb_to_xy(rgb):
    rgb = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    XYZ = lin @ M.T
    s = XYZ.sum(axis=-1, keepdims=True)
    s[s == 0] = 1e-9
    return XYZ[..., :2] / s


def dominant_wavelength(rgb):
    """Dominant wavelength in nm. Purples (non-spectral) map to 700 nm."""
    xy = srgb_to_xy(rgb)
    a = np.arctan2(xy[..., 1] - WHITE[1], xy[..., 0] - WHITE[0])
    # _ang decreases with wavelength; bring a into the same unwrapped range
    lo, hi = _ang.min(), _ang.max()
    a = np.where(a < lo, a + 2 * np.pi, a)
    a = np.where(a > hi, a - 2 * np.pi, a)
    order = np.argsort(_ang)
    wl = np.interp(a, _ang[order], _wl[order], left=np.nan, right=np.nan)
    return np.where(np.isnan(wl), 700.0, wl)


def thz(wl_nm):
    return 299792.458 / wl_nm


def freq(rgb):
    """Zamelody formula: f = 27.5 * 2^((THz - 384.35) / 55.8)"""
    return 27.5 * 2 ** ((thz(dominant_wavelength(rgb)) - 384.35) / 55.8)


def midi(rgb):
    f = freq(rgb)
    return np.round(69 + 12 * np.log2(f / 440.0)).astype(int)


def name(m):
    m = int(m)
    return f"{NAMES[m % 12]}{m // 12 - 1}"


if __name__ == '__main__':
    for lbl, c in [('red', (230, 60, 30)), ('orange', (235, 120, 40)),
                   ('yellow', (230, 200, 60)), ('teal', (90, 170, 150)),
                   ('blue', (40, 70, 110)), ('tan', (190, 150, 100))]:
        wl = dominant_wavelength(np.array(c))
        print(lbl, round(float(wl), 1), 'nm', round(float(thz(wl)), 1), 'THz',
              round(float(freq(np.array(c))), 1), 'Hz', name(midi(np.array(c))))
