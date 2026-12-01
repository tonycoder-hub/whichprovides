import subprocess

import pytest

import whichprovides


@pytest.fixture
def fake_dpkg(monkeypatch, tmp_path):
    """Emulates `dpkg -S` on a usrmerge system: "<root>/lib" is a symlink
    to "<root>/usr/lib" and dpkg matches paths as literal strings."""
    lib = tmp_path / "usr" / "lib"
    lib.mkdir(parents=True)
    (tmp_path / "lib").symlink_to("usr/lib")
    (lib / "liblzma.so.5.2.5").touch()
    (lib / "liblzma.so.5").symlink_to("liblzma.so.5.2.5")

    registered: dict[str, str] = {}
    queried: list[str] = []

    def check_output(argv, **kwargs):
        if argv[1] == "-S":
            queried.append(argv[2])
            if argv[2] in registered:
                return f"{registered[argv[2]]}: {argv[2]}\n".encode()
            raise subprocess.CalledProcessError(1, argv)
        return b"Package: " + argv[2].encode() + b"\nVersion: 5.2.5-2\n"

    monkeypatch.setattr(whichprovides.subprocess, "check_output", check_output)
    monkeypatch.setattr(
        whichprovides.PackageProvider, "which", classmethod(lambda cls, b, **kw: b)
    )
    monkeypatch.setattr(
        whichprovides.PackageProvider, "distro", staticmethod(lambda: "debian")
    )
    monkeypatch.setattr(
        whichprovides, "_package_providers", lambda: [whichprovides.DpkgPackageProvider]
    )
    return tmp_path, registered, queried


def test_path_registered_through_symlinked_directory(fake_dpkg):
    # dpkg's database lists liblzma5 under /lib, which is a symlink to /usr/lib.
    root, registered, queried = fake_dpkg
    path = str(root / "lib" / "liblzma.so.5")
    registered[path] = "liblzma5"

    result = whichprovides.whichprovides(path)

    assert list(result) == [path]
    assert result[path].package_name == "liblzma5"
    assert queried == [path]


def test_falls_back_to_resolved_path(fake_dpkg):
    # The database only knows the fully resolved path.
    root, registered, queried = fake_dpkg
    path = str(root / "lib" / "liblzma.so.5")
    resolved = str(root / "usr" / "lib" / "liblzma.so.5.2.5")
    registered[resolved] = "liblzma5"

    result = whichprovides.whichprovides(path)

    assert list(result) == [path]
    assert result[path].package_name == "liblzma5"
    assert queried == [path, resolved]


def test_inputs_resolving_to_same_file_are_all_reported(fake_dpkg):
    root, registered, _ = fake_dpkg
    registered[str(root / "usr" / "lib" / "liblzma.so.5.2.5")] = "liblzma5"
    paths = [
        str(root / "lib" / "liblzma.so.5"),
        str(root / "usr" / "lib" / "liblzma.so.5"),
    ]

    result = whichprovides.whichprovides(paths)

    assert sorted(result) == sorted(paths)
    assert {p.package_name for p in result.values()} == {"liblzma5"}
