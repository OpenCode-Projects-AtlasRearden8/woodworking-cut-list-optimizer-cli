Problem: A hobby woodworker building a 48-inch dining bench from three 8/4 walnut boards keeps overbuying because they eyeball the cut list, forget saw kerf, and end up with $180 of unusable offcuts.
Who: Beginner-to-intermediate hobby woodworkers who buy rough lumber by the board foot and cut parts in a garage shop.
Today: They sketch parts on paper or in a spreadsheet, add a guessed 10% waste factor, and drive back to the lumber yard when a rip comes up short; the guesswork hides kerf, grain direction, and reusable offcuts.
Alternatives: CutList Plus ($99+, Windows-only, feature-heavy for a single bench) and free web optimizers such as CutListOptimizer and Cut Planner (ad-heavy, require uploading measurements, handle grain poorly, and provide no offline CLI or plain-text plan kept in the project folder).
Why this wins: One offline Python command reads a small JSON cut list, respects kerf and per-part grain direction, picks the cheapest board mix, and writes a readable Markdown/JSON plan with per-board rip-and-crosscut steps while an optional local Ollama model explains tradeoffs without sending measurements to a cloud service.
VERDICT: BUILD
