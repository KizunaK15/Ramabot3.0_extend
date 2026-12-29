import math
import re


_TRIAL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_TEST_FIELDS = {
    "uji1": {"distance", "people", "frames"},
    "uji2": {"clothing"},
    "uji3": {"parameter_set", "d_ref"},
    "uji4": {"bag"},
}


def _positive_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("{} harus berupa angka.".format(name))
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("{} di luar rentang angka yang didukung.".format(name)) from exc
    if not math.isfinite(result) or result <= 0:
        raise ValueError("{} harus finite dan lebih besar dari nol.".format(name))
    return format(result, ".12g")


def _positive_integer(value, name):
    if type(value) is not int or value < 1:
        raise ValueError("{} harus integer minimal 1.".format(name))
    return str(value)


def build_vision_eval_command(payload):
    if not isinstance(payload, dict):
        raise ValueError("Body konfigurasi harus berupa object.")
    test = payload.get("test")
    if not isinstance(test, str) or test not in _TEST_FIELDS:
        raise ValueError("test harus uji1, uji2, uji3, atau uji4.")

    allowed_fields = {"test", "trial", "resources"} | _TEST_FIELDS[test]
    unknown_fields = set(payload) - allowed_fields
    if unknown_fields:
        raise ValueError("Field konfigurasi tidak dikenal: {}.".format(
            ", ".join(sorted(unknown_fields))
        ))

    trial = payload.get("trial")
    if not isinstance(trial, str) or not _TRIAL_RE.fullmatch(trial):
        raise ValueError("trial harus 1-64 karakter alfanumerik, titik, garis bawah, atau strip.")
    resources = payload.get("resources", False)
    if type(resources) is not bool:
        raise ValueError("resources harus boolean.")

    command = [
        "ros2", "run", "rama_vision_follow", "vision_eval_logger",
        test, "--trial", trial,
    ]
    if resources:
        command.append("--resources")

    if test == "uji1":
        distance = _positive_number(payload.get("distance"), "distance")
        people = _positive_integer(payload.get("people"), "people")
        frames = _positive_integer(payload.get("frames", 100), "frames")
        command.extend(("--distance", distance, "--people", people, "--frames", frames))
    elif test == "uji2":
        clothing = payload.get("clothing")
        if clothing not in ("similar", "different"):
            raise ValueError("clothing harus similar atau different.")
        command.extend(("--clothing", clothing))
    elif test == "uji3":
        parameter_set = payload.get("parameter_set")
        if parameter_set not in ("optimal", "conservative", "aggressive"):
            raise ValueError("parameter_set tidak valid.")
        command.extend(("--parameter-set", parameter_set))
        if "d_ref" in payload and payload["d_ref"] is not None:
            command.extend(("--d-ref", _positive_number(payload["d_ref"], "d_ref")))
    elif test == "uji4":
        bag = payload.get("bag", False)
        if type(bag) is not bool:
            raise ValueError("bag harus boolean.")
        if bag:
            command.append("--bag")
    return command
