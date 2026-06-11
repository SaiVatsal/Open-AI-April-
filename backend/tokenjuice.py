import re

class TokenJuice:
    def __init__(self):
        # Pattern to strip ANSI color escape sequences
        self.ansi_escape = re.compile(r'\x1b\[[0-9;]*[mGKH]')

    def strip_ansi(self, text):
        return self.ansi_escape.sub('', text)

    def compact(self, tool_name, output, exit_code=0):
        if not output:
            return ""
            
        output_str = str(output)
        
        # Keep small outputs verbatim to avoid overhead or loss of detail
        if len(output_str) <= 250:
            return output_str

        # 1. Strip ANSI color/format codes
        cleaned = self.strip_ansi(output_str)

        # 2. Command-specific parsing overrides
        if tool_name == "execute_command":
            # Compact git status noise
            if "on branch" in cleaned.lower() or "changes not staged" in cleaned.lower() or "untracked files" in cleaned.lower():
                lines = cleaned.splitlines()
                compressed_lines = []
                for line in lines:
                    line_strip = line.strip()
                    # Skip git helpful tips
                    if line_strip.startswith("(use \"git") or line_strip.startswith("use \"git"):
                        continue
                    if line_strip.startswith("no changes added to commit") or line_strip.startswith("nothing to commit"):
                        continue
                    if line_strip.startswith("On branch ") or line_strip.startswith("Your branch is "):
                        compressed_lines.append(line_strip)
                        continue
                    if line_strip:
                        compressed_lines.append(line)
                cleaned = "\n".join(compressed_lines)

        # 3. Trim empty edge lines
        lines = cleaned.splitlines()
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        # 4. Deduplicate adjacent identical lines
        deduped = []
        for line in lines:
            if not deduped or line != deduped[-1]:
                deduped.append(line)
        lines = deduped

        # 5. Head and Tail Truncation
        total_lines = len(lines)
        max_lines = 30
        if total_lines > max_lines:
            head_count = 15
            tail_count = 15
            head_lines = lines[:head_count]
            tail_lines = lines[-tail_count:]
            middle_msg = f"\n... [TokenJuice: truncated {total_lines - head_count - tail_count} lines of verbose output] ...\n"
            compacted = "\n".join(head_lines) + middle_msg + "\n".join(tail_lines)
        else:
            compacted = "\n".join(lines)

        # 6. Clamp total characters to preserve local context window
        if len(compacted) > 1500:
            compacted = compacted[:700] + f"\n\n... [TokenJuice: truncated {len(compacted) - 1400} characters] ...\n\n" + compacted[-700:]

        return compacted

token_juice = TokenJuice()
