from pathlib import Path
import re
import asyncio
import ollama
import classify_prompt # temporary: simple pattern matching for auto mode for now
from rich.console import Console
from rich.markdown import Markdown
from rich.text import Text
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import NestedCompleter
from prompt_toolkit.completion import FuzzyCompleter
from prompt_toolkit.formatted_text import FormattedText
import os
from memory import LongTermMemory

class LocalAgent:
    history = []
    history_path = ""
    model_name = ""
    vault_path = ""
    tools = []
    tool_map = {}

    def __init__(self, model_name:str, vault_path:str=None, history_path:str="", history:list[dict]=[]):
        self.history = history
        self.vault_path = Path(vault_path)
        self.history_path = Path(history_path)
        self.model_name = model_name
    
    def save_history(self):
        with open(self.history_path, 'w') as f:
            for chat in self.history:
                if chat["content"] != "" or chat["role"] == "tool":
                    f.write(f"~~~chat-msg-{chat["role"]}\n{chat["content"]}\n~~~\n")

    def read_history(self):
        # Create history file if it doesn't exist
        if not Path.is_file(self.history_path):
            if not Path.exists(self.history_path):
                return -1
            else:
                Path.touch(Path(self.history_path))

        with open(Path(self.history_path), 'r') as f:
            content = f.read()

        # Regex pattern:
        # Group 1: The role (everything after 'chat-msg:' up to the newline)
        # Group 2: The message content (everything between the backticks)
        pattern = r"~~~chat-msg-(.*?)\n(.*?)\n~~~\n"
        matches = re.findall(pattern, content, re.DOTALL)

        # Load history into list[dict] format expected by ollama
        self.history = []
        for role, message_content in matches:
            self.history.append({
                'role': role.strip(),
                'content': message_content.strip()
            })

    def set_system_prompt(self, new_system_prompt:str):
        if len(self.history) == 0:
            self.history.append({"role": "system", "content": new_system_prompt})
        if self.history[0]["role"] == "system":
            self.history[0]["content"] = new_system_prompt
        else:
            self.history.insert(0, {"role": "system", "content": new_system_prompt})
    
    def register_tool(self, tool_function, tool_descriptor:dict):
        self.tools.append(tool_descriptor)
        self.tool_map[tool_function.__name__] = tool_function

    def dispatch_tool(self, name:str,args:list):
        fn = self.tool_map.get(name)
        if not fn:
            return f"Unknown tool: {name}"
        return fn(**args)
    
    async def chat(self, prompt:str, should_think:bool=True, permission_callback=None):
        self.history.append({"role": "user", "content": prompt})
    
        while True:
            full_reply = ""
            thinking = ""
            tool_calls = None
            for chunk in ollama.chat(model=self.model_name, messages=self.history, think=should_think, stream=True, tools=self.tools):
                message = chunk["message"]
                if message.get("thinking"):
                    token = chunk["message"]["thinking"]
                    thinking += token
                    yield ("thinking", token)
                    # console.print(Text(token, style="italic dim"), end="")
                if message.get("content"):
                    token = chunk["message"]["content"]
                    full_reply += token
                    yield ("response", token)
                    # console.print(Text(token), end="")
                if message.get("tool_calls"):
                    tool_calls = message["tool_calls"]
                    yield ("tool_calls", tool_calls)

            self.history.append({"role": "assistant", "content": full_reply, "tool_calls": tool_calls})

            if not tool_calls:
                return
            
            for tool_call in tool_calls:
                name = tool_call["function"]["name"]
                args = tool_call["function"]["arguments"]
                confirm = await permission_callback(tool_call) if permission_callback != None else True
                if confirm:
                    result = self.dispatch_tool(name, args)
                else:
                    result = "User denied this action"
                self.history.append({"role": "tool", "content": result})


async def process_chat(i:str, console:Console, thinking_mode:bool, permission_callback=None):
    thinking_text = ""
    response_text = ""
    last_token_type = ""
    async for token in gemma.chat(i, thinking_mode, permission_callback):
        if token[0] == "response" and last_token_type == "thinking":
            console.print("\n\n")
        if token[0] == "thinking":
            thinking_text += token[1]
            console.print(Text(token[1], style="italic dim"), end="")
        elif token[0] == "response":
            response_text += token[1]
            console.print(Text(token[1]), end="")
        elif token[0] == "tool_calls":
            console.print(token[1])
        last_token_type = token[0]
    
    console.print("\n\n")
    console.print(Markdown(response_text))




if __name__ == "__main__":
    gemma = LocalAgent("gemma4:26b", "./vault", "./vault/rag_history.md")
    memory = LongTermMemory()

    def remember(content: list[str]):
        for fact in content:
            memory.remember(fact)
        return ""
    remember_descriptor = {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Permanently store information to remember for later.",
            "parameters": {
                "type": "object",
                "required": ["content"],
                "properties": {
                    "content": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        },
                        "description": "The list of information to be noted"
                    }
                }
            }
        }
    }

    def get_notes():
        try:
            note_list = []
            with os.scandir(gemma.vault_path) as entries:
                for entry in entries:
                    if entry.is_file() and entry.name[-3:] == ".md":
                        note_list.append(entry.name[0:-3])
            return str(note_list)
        except Exception as e:
            return f"Error getting notes: {str(e)}"
    get_notes_descriptor = {
        "type": "function",
        "function": {
            "name": "get_notes",
            "description": "Retreive a list of permanantly stored information. For use with `remember` and `recall`.",
        }
    }
    
    def recall(query:str):
        return memory.recall(query)
    recall_descriptor = {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "Retreive information from a persistent source; query should be phrased as a question.",
            "parameters": {
                "type": "object",
                "required": ["query"],
                "properties": {
                    "note_names": {
                        "type": "string",
                        "description": "The query to search your memory for"
                    }
                }
            }
        }
    }

    def write_file(content: str):
        try:
            with open("out", "w") as f:
                f.write(content)
            return f"Successfully wrote {len(content)} characters to 'out'"
        except Exception as e:
            return f"Error writing file: {str(e)}"
    write_file_descriptor = {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {
                        "type": "string",
                        "description": "The content to write to the file"
                    }
                },
                "required": ["content"]
            }
        }
    }

    def read_file(paths:list[str]):
        file_content = ""
        errors = ""
        for path in paths:
            try:
                with open(Path(path), "r") as f:
                    file_content += f"**{Path(path)}**:\n{f.read()}\n"
            except Exception as e:
                errors += f"Error error reading {Path(path)}: {str(e)}\n"
        if errors != "":
            return f"{file_content}\n**There were errors retrieving some files:**\n{errors}"
        else:
            return file_content
    read_file_descriptor = {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a list of files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "description": "The paths of the files to read"
                    }
                },
                "required": ["paths"]
            }
        }
    }

    gemma.register_tool(remember, remember_descriptor)
    gemma.register_tool(get_notes, get_notes_descriptor)
    gemma.register_tool(recall, recall_descriptor)
    gemma.register_tool(write_file, write_file_descriptor)
    gemma.register_tool(read_file, read_file_descriptor)

    gemma.read_history()

    gemma.set_system_prompt("You are a general assistant. Remember any important information about the user and other generally important information with the `remember` tool as you learn. If you are asked or beleive you are being asked about information that is potentially stored, use the `recall` tool to search for said information. Fall back on your internal knowledge as much as necessary but do not be afraid to prompt the user for information you do not have stored. Not everything is or should be stored, such as information that changes often and information that is easily derivable.")

    console = Console()
    command_completer = FuzzyCompleter(NestedCompleter.from_nested_dict({
    "/q": None,
    "/thinking": {
        "auto",
        "reasoning",
        "direct"
    }
    }))

    async def confirm_async(tool_call) -> bool:
        console.print(f"Allow tool call?\n{tool_call}")
        
        while True:
            response = input("Allow? (y/n): ").lower().strip()
            if response in ('y', 'yes'):
                return True
            elif response in ('n', 'no'):
                return False
            else:
                print("Please enter 'y' or 'n'")
        
    session = PromptSession()
    thinking_mode = "auto"
    while True:
        i = session.prompt(
            "> ",
            completer=command_completer,
            complete_in_thread=True,
            multiline=True,
            show_frame=True,
            complete_while_typing=True,
            placeholder=FormattedText([("fg:#888888", "Start typing or type \"/\" to enter a command...")])
        )
        if i.lower() == "/q":
            print(gemma.history)
            gemma.save_history()
            quit()
        elif i.lower()[0:9] == "/thinking":
            arg = i.lower()[10:]
            if arg not in ("auto", "reasoning", "direct"):
                console.print("Invalid thinking mode.")
                continue
            else:
                thinking_mode = arg
                console.print(f"Thinking mode set to: {arg}")
                continue
        if thinking_mode == "auto":
            should_think = classify_prompt.route_prompt(i)
        else:
            should_think = not thinking_mode == "direct"
        asyncio.run(process_chat(i, console, should_think, confirm_async))
