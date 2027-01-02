"""Compare the connections read from ``.sld`` files with Elplek's result files.

Elplek writes the position of the fault at the head of its result files, such
as "Fault at the common point of Z1 CT1". It gets the text from the nodes that
it finds on the drawing, so each file checks those nodes near the fault. The
port reads the diagram of each export and must give the same text.
"""

from pathlib import Path

from elplek.sld import read_sld, sld_fault_position

HERE = Path(__file__).parent

# Diagrams whose name differs from that of the export.
DIAGRAMS = {
    "asm_coupled_generator_fault": "asm_coupled_fault",
    "asm_coupled_motor_fault": "asm_coupled_fault",
    "asm_generator_fault": "asm_motor_fault",
    "fault_line_to_line": "earth_fault_base",
    "fault_line_to_line_to_earth": "earth_fault_base",
    "fault": "earth_fault_base",
    "relay_coordination_impedances": "relay_coordination",
}


def reference_positions() -> dict[str, tuple[str, str]]:
    """Diagram name and Elplek's text for every export that has one."""
    positions = {}
    for path in sorted((HERE / "exports").glob("*.txt")):
        for line in path.read_bytes().decode("latin-1").splitlines():
            if line.startswith("Fault at"):
                name = path.stem.removesuffix("_three_phase")
                positions[path.name] = (DIAGRAMS.get(name, name), " ".join(line.split()))
                break
    return positions


def main() -> None:
    failures = 0
    positions = reference_positions()
    for export, (diagram, expected) in positions.items():
        actual = sld_fault_position(read_sld(HERE / "sld" / f"{diagram}.sld"))
        failures += actual != expected
        print(f"{'ok  ' if actual == expected else 'FAIL'} {export}: {actual!r}, Elplek {expected!r}")
    print(f"{len(positions)} exports, {failures} differences")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
