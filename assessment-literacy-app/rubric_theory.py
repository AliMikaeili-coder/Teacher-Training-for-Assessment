"""
Theoretical anchors and internal validation for rubric generation, application, and training.
When generating, applying, or training rubric content, the system grounds output in these
theorists and reflects their principles in the background logic.
"""

# Required theoretical anchors (principles reflected in prompts and linter)
THEORETICAL_ANCHORS = """
• Sadler: Clear criteria, performance standards, and feedback that communicates quality.
• Brookhart: Student-friendly descriptors, formative feedback usability, appropriate analytic/holistic structure.
• Dawson: Rubric clarity, structural integrity, reliability, and fairness safeguards.
• Jonsson & Svingby: Scorer calibration support and reliability awareness.
• Popham: Instructional usefulness; avoid unnecessary rubric complexity.
"""

# System requirements for all rubric outputs
SYSTEM_REQUIREMENTS = """
1. All rubric outputs must include observable, measurable descriptors.
2. Rubric levels must show clear developmental progression.
3. The system must include reliability and fairness guardrails internally.
4. If user input produces weak or vague rubric criteria, automatically revise and strengthen them.
5. Training or learning modules must include rubric critique, calibration, and quality evaluation steps.
"""

# Internal validation check (verified before returning rubric output)
INTERNAL_VALIDATION_CHECK = """
Before returning output, verify:
• Standards clarity
• Descriptor observability
• Level progression consistency
• Reliability support present
• Student usability maintained
"""

# Combined system prompt block for AI rubric tasks
RUBRIC_THEORY_SYSTEM_BLOCK = f"""
Ground your rubric design in established rubric theory and reflect these principles:

THEORETICAL ANCHORS:
{THEORETICAL_ANCHORS}

SYSTEM REQUIREMENTS:
{SYSTEM_REQUIREMENTS}

INTERNAL VALIDATION (apply before finalizing):
{INTERNAL_VALIDATION_CHECK}
"""
