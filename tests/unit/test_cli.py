from pathlib import Path

from ocr_to_epub.cli import build_parser


def test_parser_defaults_output_and_report() -> None:
    parser = build_parser()
    args = parser.parse_args(["convert", "book.pdf"])
    assert args.input == Path("book.pdf")
    assert args.engine == "auto"
    assert args.dpi == 250
    assert args.resume is True
    assert args.auto_download_models is True


def test_parser_accepts_remote_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(["convert", "book.pdf", "--engine", "openai", "--allow-remote", "--no-resume"])
    assert args.engine == "openai"
    assert args.allow_remote is True
    assert args.resume is False
