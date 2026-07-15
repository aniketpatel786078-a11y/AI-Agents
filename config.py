import os
import json
import threading
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from tkinter.scrolledtext import ScrolledText
from tkinter import filedialog, messagebox
from google import genai
from google.genai import types
import markdown
from docx import Document
from reportlab.pdfgen import canvas
import time

# Load configuration
def load_config():
    try:
        with open("config.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        messagebox.showerror("Configuration Error", "config.json file does not exist or has incorrect format")
        return None

CONFIG = load_config()
if not CONFIG:
    exit()

# Agent role definitions
AGENTS = {
    "creative": {
        "name": "Creative Thinker",
        "emoji": "💡",
        "color": "#00ff66",
        "instruction": "You are a senior creative strategist, expert at proposing breakthrough innovative solutions. Please provide creative, memorable initial solutions for user needs, focusing on innovation and virality."
    },
    "critic": {
        "name": "Critical Analyst",
        "emoji": "🔍",
        "color": "#ff3333",
        "instruction": "You are a rigorous project evaluator, expert at identifying loopholes and risks in solutions. Please carefully analyze the input solution, point out its potential risks, implementation difficulties, and logical flaws, do not propose modification suggestions."
    },
    "optimizer": {
        "name": "Solution Optimizer",
        "emoji": "⚡",
        "color": "#ffcc00",
        "instruction": "You are a solution optimization expert, expert at addressing the shortcomings of solutions. Please modify the solution based on retaining the core creativity of the Creative Thinker, targeting the issues raised by the Critical Analyst, to make the solution more implementable."
    },
    "integrator": {
        "name": "Final Integrator",
        "emoji": "📋",
        "color": "#0099ff",
        "instruction": "You are a project implementation expert, expert at turning solutions into executable processes. Please organize the final solution into a structured output, including 5 sections: Core Creativity, Execution Steps, Resource Requirements, Expected Results, Risk Mitigation Measures, output in Markdown table format."
    }
}

class AdvancedAgentDebateApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🤖 Multi-Agent Collaborative Brainstorming System")
        self.root.geometry("1200x800")
        self.is_debating = False
        self.cancel_requested = False
        self.token_usage = 0
        self.start_time = 0
        self.history = []
        self.context = ""
        
        # Initialize Gemini client
        try:
            self.client = genai.Client(api_key=CONFIG["api_key"])
        except Exception as e:
            messagebox.showerror("API Initialization Failed", f"Please check if the API key is correct:\n{e}")
            exit()

        self.setup_ui()
        self.load_history()

    def setup_ui(self):
        # Top control bar
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill=X)

        ttk.Label(control_frame, text="Problem/Requirement Description:", font=("Arial", 10, "bold")).pack(side=LEFT, padx=5)
        self.problem_entry = ttk.Entry(control_frame, width=60)
        self.problem_entry.pack(side=LEFT, padx=5, expand=True, fill=X)
        self.problem_entry.insert(0, "Design a viral marketing campaign for a new college student social app")

        # Toolbar
        tool_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        tool_frame.pack(fill=X)

        self.start_btn = ttk.Button(tool_frame, text="🚀 Start Debate", command=self.start_debate_thread, bootstyle=SUCCESS)
        self.start_btn.pack(side=LEFT, padx=5)

        self.cancel_btn = ttk.Button(tool_frame, text="⏹ Cancel Debate", command=self.cancel_debate, bootstyle=DANGER, state=DISABLED)
        self.cancel_btn.pack(side=LEFT, padx=5)

        self.upload_btn = ttk.Button(tool_frame, text="📤 Upload Background Context", command=self.upload_context, bootstyle=INFO)
        self.upload_btn.pack(side=LEFT, padx=5)

        self.export_btn = ttk.Button(tool_frame, text="📥 Export Results", command=self.export_result, bootstyle=WARNING, state=DISABLED)
        self.export_btn.pack(side=LEFT, padx=5)

        self.history_btn = ttk.Button(tool_frame, text="📚 History", command=self.show_history, bootstyle=SECONDARY)
        self.history_btn.pack(side=LEFT, padx=5)

        # Parameter configuration area
        # Make sure all lines below start with the exact same amount of spaces/tabs:
        param_frame = ttk.LabelFrame(self.root, text="Debate Parameters")
        param_frame.pack(padx=10, pady=10)
        ttk.Label(param_frame, text="Model Selection:").grid(row=0, column=0, padx=5, sticky=W)
        self.model_var = ttk.StringVar(value=CONFIG["default_model"])
        model_combo = ttk.Combobox(param_frame, textvariable=self.model_var, values=["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"], state="readonly")
        model_combo.grid(row=0, column=1, padx=5)

        ttk.Label(param_frame, text="Creativity Level:").grid(row=0, column=2, padx=5, sticky=W)
        self.temp_var = ttk.DoubleVar(value=CONFIG["temperature"])
        ttk.Scale(param_frame, from_=0.1, to=1.5, variable=self.temp_var, orient=HORIZONTAL, length=150).grid(row=0, column=3, padx=5)

        ttk.Label(param_frame, text="Debate Rounds:").grid(row=0, column=4, padx=5, sticky=W)
        self.rounds_var = ttk.IntVar(value=CONFIG["max_rounds"])
        ttk.Spinbox(param_frame, from_=1, to=5, textvariable=self.rounds_var, width=5).grid(row=0, column=5, padx=5)

        # Status bar
        self.status_var = ttk.StringVar(value="Ready")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=SUNKEN, anchor=W)
        status_bar.pack(side=BOTTOM, fill=X)

        # Main display area
        display_frame = ttk.Frame(self.root, padding=10)
        display_frame.pack(fill=BOTH, expand=True)

        # Agent display columns
        self.agent_displays = {}
        for idx, (agent_id, agent_info) in enumerate(AGENTS.items()):
            col_frame = ttk.LabelFrame(display_frame, text=f"{agent_info['emoji']} {agent_info['name']}", padding=5)
            col_frame.grid(row=0, column=idx, padx=5, pady=5, sticky=NSEW)
            display = ScrolledText(col_frame, wrap=WORD, font=("Consolas", 10), height=20)
            display.pack(fill=BOTH, expand=True)
            self.agent_displays[agent_id] = display
            display_frame.columnconfigure(idx, weight=1)
        display_frame.rowconfigure(0, weight=1)

        # Final result area
        result_frame = ttk.LabelFrame(self.root, text="📌 Final Optimized Solution", padding=10)
        result_frame.pack(fill=X, padx=10, pady=5)
        self.result_display = ScrolledText(result_frame, wrap=WORD, font=("Consolas", 11), height=8)
        self.result_display.pack(fill=X)

    def append_text(self, display_widget, text):
        display_widget.insert(END, text)
        display_widget.see(END)

    def upload_context(self):
        file_path = filedialog.askopenfilename(title="Select Background Context File", filetypes=[("Text/Word Files", "*.txt *.docx"), ("All Files", "*.*")])
        if not file_path:
            return
        try:
            if file_path.endswith(".txt"):
                with open(file_path, "r", encoding="utf-8") as f:
                    self.context = f.read()
            elif file_path.endswith(".docx"):
                doc = Document(file_path)
                self.context = "\n".join([para.text for para in doc.paragraphs])
            messagebox.showinfo("Success", "Background context uploaded successfully!")
        except Exception as e:
            messagebox.showerror("Upload Failed", f"Error reading file:\n{e}")

    def start_debate_thread(self):
        user_problem = self.problem_entry.get().strip()
        if not user_problem:
            messagebox.showwarning("Warning", "Please enter a problem first!")
            return

        if self.is_debating:
            messagebox.showwarning("Warning", "A debate is already running!")
            return

        self.is_debating = True
        self.cancel_requested = False
        self.start_time = time.time()
        self.token_usage = 0
        self.export_btn.config(state=DISABLED)
        self.start_btn.config(state=DISABLED)
        self.cancel_btn.config(state=NORMAL)

        # Clear all displays
        for display in self.agent_displays.values():
            display.delete(1.0, END)
        self.result_display.delete(1.0, END)

        # Start background thread
        threading.Thread(target=self.run_ai_debate, args=(user_problem,), daemon=True).start()

    def cancel_debate(self):
        self.cancel_requested = True
        self.status_var.set("Cancelling debate...")

    def run_ai_debate(self, problem):
        try:
            full_input = f"User Requirement: {problem}\n\nBackground Context:\n{self.context}" if self.context else f"User Requirement: {problem}"
            current_solution = None
            total_rounds = self.rounds_var.get()

            for round_num in range(1, total_rounds + 1):
                if self.cancel_requested:
                    break

                self.status_var.set(f"Round {round_num}/{total_rounds} in progress...")

                # Phase 1: Creative Thinker generates initial/updated solution
                self.append_text(self.agent_displays["creative"], f"\n\n=== Round {round_num} ===\n💡 Generating creative solution...\n")
                creative_prompt = f"{full_input}\n\nPrevious solution (if any):\n{current_solution}" if current_solution else full_input
                creative_resp = self.call_api(creative_prompt, AGENTS["creative"]["instruction"])
                current_solution = creative_resp
                self.append_text(self.agent_displays["creative"], creative_resp)

                if self.cancel_requested:
                    break

                # Phase 2: Critical Analyst reviews the solution
                self.append_text(self.agent_displays["critic"], f"\n\n=== Round {round_num} ===\n🔍 Analyzing solution flaws...\n")
                critic_resp = self.call_api(f"Review the following solution and point out all flaws and risks:\n{current_solution}", AGENTS["critic"]["instruction"])
                self.append_text(self.agent_displays["critic"], critic_resp)

                if self.cancel_requested:
                    break

                # Phase 3: Solution Optimizer improves the solution
                self.append_text(self.agent_displays["optimizer"], f"\n\n=== Round {round_num} ===\n⚡ Optimizing solution...\n")
                optimizer_prompt = f"Original solution:\n{current_solution}\n\nIdentified flaws:\n{critic_resp}\n\nPlease improve the solution to address all flaws while keeping the core creativity."
                optimizer_resp = self.call_api(optimizer_prompt, AGENTS["optimizer"]["instruction"])
                current_solution = optimizer_resp
                self.append_text(self.agent_displays["optimizer"], optimizer_resp)

            if not self.cancel_requested:
                # Phase 4: Final Integrator structures the output
                self.append_text(self.agent_displays["integrator"], "\n\n📋 Structuring final solution...\n")
                integrator_resp = self.call_api(f"Please structure the following solution into the required format:\n{current_solution}", AGENTS["integrator"]["instruction"])
                self.append_text(self.agent_displays["integrator"], integrator_resp)
                self.append_text(self.result_display, integrator_resp)

                # Save to history
                self.save_history(problem, integrator_resp)
                self.export_btn.config(state=NORMAL)
                self.status_var.set(f"Debate completed! Total time: {time.time() - self.start_time:.1f}s, Token usage: {self.token_usage}")
            else:
                self.status_var.set("Debate cancelled by user")

        except Exception as e:
            messagebox.showerror("Error", f"Debate failed:\n{e}")
            self.status_var.set("Debate failed")
        finally:
            self.is_debating = False
            self.start_btn.config(state=NORMAL)
            self.cancel_btn.config(state=DISABLED)

    def call_api(self, prompt, system_instruction, max_retries=3):
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model_var.get(),
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=self.temp_var.get()
                    )
                )
                self.token_usage += response.usage_metadata.total_token_count
                return response.text
            except Exception as e:
                if attempt == max_retries - 1:
                    raise e
                time.sleep(1)

    def save_history(self, problem, result):
        history_entry = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "problem": problem,
            "result": result,
            "model": self.model_var.get(),
            "rounds": self.rounds_var.get(),
            "token_usage": self.token_usage
        }
        self.history.append(history_entry)
        with open("debate_history.json", "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    def load_history(self):
        try:
            if os.path.exists("debate_history.json"):
                with open("debate_history.json", "r", encoding="utf-8") as f:
                    self.history = json.load(f)
        except:
            self.history = []

    def show_history(self):
        history_window = ttk.Toplevel(self.root)
        history_window.title("Debate History")
        history_window.geometry("800x600")

        listbox = ttk.Listbox(history_window, font=("Consolas", 10))
        listbox.pack(fill=BOTH, expand=True, padx=10, pady=10)

        for entry in self.history:
            listbox.insert(END, f"{entry['timestamp']} - {entry['problem'][:50]}...")

        def load_selected():
            selection = listbox.curselection()
            if not selection:
                return
            entry = self.history[selection[0]]
            self.result_display.delete(1.0, END)
            self.result_display.insert(END, entry["result"])
            history_window.destroy()

        ttk.Button(history_window, text="Load Selected Result", command=load_selected, bootstyle=SUCCESS).pack(pady=5)

    def export_result(self):
        result = self.result_display.get(1.0, END).strip()
        if not result:
            messagebox.showwarning("Warning", "No result to export!")
            return

        file_types = [
            ("PDF File", "*.pdf"),
            ("Word File", "*.docx"),
            ("Markdown File", "*.md"),
            ("Text File", "*.txt")
        ]
        file_path = filedialog.asksaveasfilename(title="Export Result", filetypes=file_types, defaultextension=".md")
        if not file_path:
            return

        try:
            if file_path.endswith(".txt"):
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(result)
            elif file_path.endswith(".md"):
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(result)
            elif file_path.endswith(".docx"):
                doc = Document()
                doc.add_paragraph(result)
                doc.save(file_path)
            elif file_path.endswith(".pdf"):
                c = canvas.Canvas(file_path)
                text = c.beginText(40, 750)
                for line in result.split("\n"):
                    text.textLine(line)
                c.drawText(text)
                c.save()
            messagebox.showinfo("Success", "Result exported successfully!")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Error exporting file:\n{e}")

if __name__ == "__main__":
    root = ttk.Window(themename="darkly")
    app = AdvancedAgentDebateApp(root)
    root.mainloop()