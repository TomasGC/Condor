"""Reading a project's .github/condor.yml: what is accepted, what is refused and how the refusal is named."""
import json

import pytest
import read_settings

NOTHING = {"tools": [], "env": {}}


def project(tmp_path, text=None, scripts=(".github/tools/ffmpeg.sh",)):
    for script in scripts:
        path = tmp_path / script
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("true\n", encoding="utf-8")
    if text is not None:
        (tmp_path / ".github").mkdir(exist_ok=True)
        (tmp_path / ".github" / "condor.yml").write_text(text, encoding="utf-8")
    return tmp_path


def refused(tmp_path, text, **kwargs):
    with pytest.raises(read_settings.SettingsError) as error:
        read_settings.load(project(tmp_path, text, **kwargs))
    return str(error.value)


@pytest.mark.parametrize("text", [None, "", "# only a comment\n", "{}\n", "tools: {}\nenv: {}\n"])
def test_no_settings_means_no_tools_and_no_variables(tmp_path, text):
    assert read_settings.load(project(tmp_path, text)) == NOTHING


def test_tools_keep_the_order_of_the_file(tmp_path):
    text = (
        "tools:\n"
        "  zulu: {jobs: [unit], script: .github/tools/z.sh}\n"
        "  alpha: {jobs: [coverage, linux], script: .github/tools/a.sh}\n"
    )
    settings = read_settings.load(project(tmp_path, text, scripts=(".github/tools/z.sh", ".github/tools/a.sh")))
    assert settings["tools"] == [
        {"name": "zulu", "script": ".github/tools/z.sh", "jobs": ["unit"]},
        {"name": "alpha", "script": ".github/tools/a.sh", "jobs": ["coverage", "linux"]},
    ]


def test_variables_are_read_per_job_and_kept_literal(tmp_path):
    text = 'env:\n  unit:\n    JAVA_TOOL_OPTIONS: -Duser.timezone=Asia/Kolkata\n    ODD: "a b \'c\' $HOME `x`"\n'
    assert read_settings.load(project(tmp_path, text))["env"] == {
        "unit": {"JAVA_TOOL_OPTIONS": "-Duser.timezone=Asia/Kolkata", "ODD": "a b 'c' $HOME `x`"}
    }


def test_every_job_name_is_accepted(tmp_path):
    jobs = ["unit", "integration-mock", "integration-real", "coverage", "android", "windows", "linux"]
    text = f"tools:\n  t: {{jobs: {json.dumps(jobs)}, script: .github/tools/ffmpeg.sh}}\n"
    assert read_settings.load(project(tmp_path, text))["tools"][0]["jobs"] == jobs
    assert list(read_settings.JOBS) == jobs


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("toolz: {}\n", ["toolz"]),
        ("tools:\n  t: {jobs: [unit], script: .github/tools/ffmpeg.sh, run: x}\n", ["tools.t", "run"]),
        ("tools:\n  t: {jobs: [e2e], script: .github/tools/ffmpeg.sh}\n", ["tools.t", "e2e"]),
        ("env:\n  e2e: {A: b}\n", ["env", "e2e"]),
        ("tools:\n  t: {script: .github/tools/ffmpeg.sh}\n", ["tools.t", "jobs"]),
        ("tools:\n  t: {jobs: [unit]}\n", ["tools.t", "script"]),
        ("tools:\n  t: {jobs: [], script: .github/tools/ffmpeg.sh}\n", ["tools.t", "jobs"]),
        ("tools:\n  t: {jobs: unit, script: .github/tools/ffmpeg.sh}\n", ["tools.t", "jobs"]),
        ("tools:\n  t: {jobs: [unit, unit], script: .github/tools/ffmpeg.sh}\n", ["tools.t", "unit"]),
        ("tools:\n  'a b': {jobs: [unit], script: .github/tools/ffmpeg.sh}\n", ["a b"]),
        ("tools: [a]\n", ["tools"]),
        ("env: [a]\n", ["env"]),
        ("env:\n  unit: x\n", ["env.unit"]),
        ("- a\n", ["mapping"]),
        ("tools: {\n", ["YAML"]),
        ("env: {}\nenv: {}\n", ["env", "twice"]),
        ("env:\n  unit: {A: b, A: c}\n", ["A", "twice"]),
    ],
)
def test_a_bad_file_is_refused_naming_the_problem(tmp_path, text, names):
    message = refused(tmp_path, text)
    for name in names:
        assert name in message


@pytest.mark.parametrize(
    "script",
    [
        "/etc/x.sh",
        "C:/x.sh",
        "../x.sh",
        ".github/../../x.sh",
        ".github\\\\tools\\\\ffmpeg.sh",
        ".github/tools/missing.sh",
        ".github/tools",
        "",
        "5",
    ],
)
def test_a_script_that_is_not_a_file_of_the_project_is_refused(tmp_path, script):
    value = script if script == "5" else f'"{script}"'
    message = refused(tmp_path, f"tools:\n  t: {{jobs: [unit], script: {value}}}\n")
    assert "tools.t.script" in message


@pytest.mark.parametrize(
    "name",
    ["GITHUB_TOKEN", "github_env", "RUNNER_TEMP", "PATH", "Path", "FIXTURES_DIR", "REQUIRE_FIXTURES", "1A", "A-B", "A B"],
)
def test_a_reserved_or_malformed_variable_name_is_refused(tmp_path, name):
    assert name in refused(tmp_path, f"env:\n  unit:\n    '{name}': x\n")


@pytest.mark.parametrize("value", ['"a\\nb"', '"a\\rb"', '"a\\0b"', "5", "true", "[a]", "null"])
def test_a_value_that_is_not_one_line_of_text_is_refused(tmp_path, value):
    assert "env.unit.A" in refused(tmp_path, f"env:\n  unit:\n    A: {value}\n")


def test_main_writes_the_settings_as_one_output_line_and_prints_them(tmp_path, monkeypatch, capsys):
    output = tmp_path / "output"
    monkeypatch.setenv("CONDOR_DIRECTORY", str(project(tmp_path, "env:\n  unit: {A: b}\n")))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    assert read_settings.main() == 0

    lines = output.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0].removeprefix("settings=")) == {"tools": [], "env": {"unit": {"A": "b"}}}
    assert '"A": "b"' in capsys.readouterr().out


def test_main_reports_a_bad_file_as_one_error_line_and_writes_no_output(tmp_path, monkeypatch, capsys):
    output = tmp_path / "output"
    monkeypatch.setenv("CONDOR_DIRECTORY", str(project(tmp_path, "tools: {\n")))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    assert read_settings.main() == 1

    printed = capsys.readouterr().out.splitlines()
    assert len(printed) == 1
    assert printed[0].startswith("::error::.github/condor.yml: ")
    assert not output.exists()


def test_a_python_tag_is_refused_and_never_run(tmp_path):
    text = f"env: !!python/object/apply:os.mkdir ['{(tmp_path / 'made').as_posix()}']\n"
    assert "YAML" in refused(tmp_path, text)
    assert not (tmp_path / "made").exists()
