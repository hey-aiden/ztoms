import io
import zipfile

from harness.app.export import zip_dir


def test_zip_dir_includes_files_and_excludes_artifacts(tmp_path):
    src = tmp_path / "app"
    (src / "frontend" / "src").mkdir(parents=True)
    (src / "frontend" / "src" / "App.tsx").write_text("export default App")
    (src / "frontend" / "package.json").write_text("{}")
    (src / "frontend" / "node_modules" / "react").mkdir(parents=True)
    (src / "frontend" / "node_modules" / "react" / "index.js").write_text("x")
    (src / "frontend" / "dist").mkdir(parents=True)
    (src / "frontend" / "dist" / "index.html").write_text("built")

    data = zip_dir(src)
    zf = zipfile.ZipFile(io.BytesIO(data))
    names = set(zf.namelist())

    assert "frontend/src/App.tsx" in names
    assert "frontend/package.json" in names
    assert not any("node_modules" in n for n in names)
    assert not any("dist" in n for n in names)
