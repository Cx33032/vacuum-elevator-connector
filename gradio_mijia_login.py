"""Mijia QR code login that returns the QR code as an image.

``mijiaAPI``'s own ``QRlogin`` prints the QR code in the terminal. This
subclass is meant for a GUI (e.g. Gradio): show the image from
``generate_qr_code()`` to the user, then call ``get_auth()`` which waits for
the scan and returns the auth data.

    login = GradioMijiaLogin()
    image, qr_data = login.generate_qr_code()
    # ... display `image` ...
    auth = login.get_auth(qr_data)
"""
import json
import time
from urllib import parse

import qrcode
import requests
from mijiaAPI import mijiaLogin
from mijiaAPI.urls import qrURL

LOGIN_TIMEOUT = 60  # seconds to wait for the user to scan the QR code


class LoginError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"Error code: {code}, message: {message}")


def _parse_jsonp(text: str) -> dict:
    """Xiaomi answers with ``&&&START&&&{...}``: drop the 11-char prefix."""
    return json.loads(text[11:])


class GradioMijiaLogin(mijiaLogin):
    def _request_qr_login(self) -> dict:
        """Ask Xiaomi for a QR login session (contains ``loginUrl`` and ``lp``)."""
        data = self._get_index()
        location_parsed = parse.parse_qs(parse.urlparse(data["location"]).query)
        params = {
            "_qrsize": 240,
            "qs": data["qs"],
            "bizDeviceType": "",
            "callback": data["callback"],
            "_json": "true",
            "theme": "",
            "sid": "xiaomiio",
            "needTheme": "false",
            "showActiveX": "false",
            "serviceParam": location_parsed["serviceParam"][0],
            "_local": "zh_CN",
            "_sign": data["_sign"],
            "_dc": str(int(time.time() * 1000)),
        }
        ret = self.session.get(qrURL + "?" + parse.urlencode(params))
        if ret.status_code != 200:
            raise LoginError(ret.status_code, f"Failed to get QR code URL, {ret.text}")
        ret_data = _parse_jsonp(ret.text)
        if ret_data["code"] != 0:
            raise LoginError(ret_data["code"], ret_data["desc"])
        return ret_data

    def generate_qr_code(self) -> tuple:
        """Return ``(PIL.Image, qr_data)``. Pass ``qr_data`` to ``get_auth``."""
        qr_data = self._request_qr_login()
        qr_img = qrcode.make(qr_data["loginUrl"]).get_image()
        return qr_img, qr_data

    def get_auth(self, qr_data: dict) -> dict:
        """Wait until the QR code from ``generate_qr_code`` is scanned; return auth data."""
        try:
            ret = self.session.get(qr_data["lp"], timeout=LOGIN_TIMEOUT, headers={"Connection": "keep-alive"})
        except requests.exceptions.Timeout:
            raise LoginError(-1, "Timeout, please try again")
        if ret.status_code != 200:
            raise LoginError(ret.status_code, f"Failed to wait for login, {ret.text}")
        ret_data = _parse_jsonp(ret.text)
        if ret_data["code"] != 0:
            raise LoginError(ret_data["code"], ret_data["desc"])

        ret = self.session.get(ret_data["location"])
        if ret.status_code != 200:
            raise LoginError(ret.status_code, f"Failed to get location, {ret.text}")
        cookies = self.session.cookies.get_dict()

        self.auth_data = {
            "userId": ret_data["userId"],
            "ssecurity": ret_data["ssecurity"],
            "deviceId": self.deviceId,
            "serviceToken": cookies["serviceToken"],
        }
        return self.auth_data

    def QRlogin(self) -> tuple:
        """Log in and return ``(PIL.Image, auth_data)``.

        Note: this blocks until the code is scanned *before* returning the image,
        so the image can't be shown in time. Prefer ``generate_qr_code`` +
        ``get_auth``. Kept for backward compatibility.
        """
        qr_img, qr_data = self.generate_qr_code()
        return qr_img, self.get_auth(qr_data)
