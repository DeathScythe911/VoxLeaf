//go:build !windows

package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestRemoval(t *testing.T) {
	base := t.TempDir()
	root := filepath.Join(base, "VoxLeafDesktop", "lean-1", release)
	data := filepath.Join(base, "VoxLeaf")
	models := filepath.Join(data, "models")
	for _, p := range []string{models, filepath.Join(filepath.Dir(root), "env"), filepath.Join(filepath.Dir(root), "python"), filepath.Join(root, "static"), filepath.Join(root, "voxleaf"), filepath.Join(root, "scripts")} {
		if err := os.MkdirAll(p, 0700); err != nil {
			t.Fatal(err)
		}
	}
	write := func(file, value string) {
		if e := os.WriteFile(file, []byte(value), 0600); e != nil {
			t.Fatal(e)
		}
	}
	for _, name := range payloadFiles() {
		os.MkdirAll(filepath.Dir(filepath.Join(root, name)), 0700)
		write(filepath.Join(root, name), "files")
	}
	write(filepath.Join(data, "books.db"), "private")
	write(filepath.Join(models, "model.bin"), "model")
	write(filepath.Join(root, "installed"), "ok")
	if installed(root) {
		t.Fatal("old launcher was not upgraded")
	}
	write(filepath.Join(root, "installed"), release)
	if uninstall(root, data, models, "key") == nil {
		t.Fatal("missing confirmation")
	}
	write(filepath.Join(root, ".remove-confirmed"), "key")
	if uninstall(root, data, models, "another") == nil {
		t.Fatal("stale confirmation")
	}
	if uninstall(root, data, filepath.Join(root, "static"), "key") == nil {
		t.Fatal("nested data")
	}
	if !installed(root) {
		t.Fatal("unexpected deletion")
	}
	if e := uninstall(root, data, models, "key"); e != nil {
		t.Fatal(e)
	}
	for _, file := range []string{filepath.Join(data, "books.db"), filepath.Join(models, "model.bin")} {
		if _, e := os.Stat(file); e != nil {
			t.Fatal(e)
		}
	}
	if _, e := os.Stat(filepath.Join(filepath.Dir(root), "env")); e != nil {
		t.Fatal("shared runtime deleted")
	}
}

func TestUpdate(t *testing.T) {
	old := filepath.Join(t.TempDir(), "lean-1")
	root := filepath.Join(old, release)
	os.MkdirAll(filepath.Join(old, "static"), 0700)
	legacy := filepath.Join(old, "static", "app.js")
	os.WriteFile(legacy, []byte("Wide"), 0600)
	if err := repairBundle(root); err != nil {
		t.Fatal(err)
	}
	if !matchesBundle(root) {
		t.Fatal("New installation incomplete")
	}
	target := filepath.Join(root, "static", "studio.js")
	b, _ := os.ReadFile(target)
	if len(b) == 0 {
		t.Fatal("Missing Studio code")
	}
	b[0] ^= 1
	os.WriteFile(target, b, 0600)
	os.WriteFile(filepath.Join(root, "installed"), []byte(release), 0600)
	if !installed(root) || matchesBundle(root) {
		t.Fatal("stale same-size file ignored")
	}
	if err := repairBundle(root); err != nil || !matchesBundle(root) {
		t.Fatal("repair failed", err)
	}
	before, _ := os.ReadFile(legacy)
	if string(before) != "Wide" {
		t.Fatal("old installation overwritten")
	}
	os.WriteFile(legacy, []byte("Old version reinstalled"), 0600)
	if !matchesBundle(root) {
		t.Fatal("shared code")
	}
}
