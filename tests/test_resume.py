from compressor import server


def test_the_saved_list_brings_back_only_files_still_there(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    kept, gone = tmp_path / "a.png", tmp_path / "b.mp4"
    kept.write_bytes(b"x")
    gone.write_bytes(b"x")
    monkeypatch.setitem(server.ITEMS, 901, {"path": str(kept), "kind": "image"})
    monkeypatch.setitem(server.ITEMS, 902, {"path": str(gone), "kind": "video"})
    server.save_run_list(7, [901, 902])
    gone.unlink()
    assert server.restore_run_list(8) == []  # another run's list is not used
    assert [i["path"] for i in server.restore_run_list(7)] == [str(kept)]
