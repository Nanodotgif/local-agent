import ollama
from rich.console import Console
from rich.markdown import Markdown
from rich.text import Text
from rich.live import Live
import re
import os
import classify_prompt
from prompt_toolkit import choice
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import NestedCompleter
from prompt_toolkit.completion import FuzzyCompleter
from prompt_toolkit.formatted_text import FormattedText

CHAT_HISTORY_PATH = "./vault/project_help.md"
VAULT_PATH = "./vault"

# history = [{"role": "system", "content": "You are a general assistant. Remember any important information about the user and other generally important information with the `remember` tool as you learn. If you are asked or beleive you are being asked about information that is potentially stored, use the `get_notes` tool to assess whether or not said infromation exists in your database and the `recall` tool to read said information. Fall back on your internal knowledge as much as necessary but do not be afraid to prompt the user for information you do not have stored. Not everything is or should be stored, such as information that changes often and information that is easily derivable."}]
history = []
tools = []
console = Console()

#### TOOLS TESTING
def add_two_numbers(a, b):
    return str(int(a) + int(b))

def write_file(content: str):
    try:
        with open("out", "w") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to 'out'"
    except Exception as e:
        return f"Error writing file: {str(e)}"
    
def remember(note_name: str, content: str):
    try:
        with open(f"{VAULT_PATH}/{note_name}.md", "w") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to {VAULT_PATH}/{note_name}.md"
    except Exception as e:
        return f"Error writing file: {str(e)}"

def get_notes():
    try:
        note_list = []
        with os.scandir(VAULT_PATH) as entries:
            for entry in entries:
                if entry.is_file() and entry.name[-3:] == ".md":
                    note_list.append(entry.name[0:-3])
        return str(note_list)
    except Exception as e:
        return f"Error getting notes: {str(e)}"

def recall(note_names: list[str]):
    note_content = ""
    errors = ""
    for note_name in note_names:
        try:
            with open(f"{VAULT_PATH}/{note_name}.md", "r") as f:
                note_content += f"**{note_name}**:\n{f.read()}\n"
        except Exception as e:
            errors += f"Error error recalling {note_name}: {str(e)}\n"
    if errors != "":
        return f"{note_content}\n**There were errors retrieving some notes:**\n{errors}"
    else:
        return note_content



tools.append({
    "type": "function",
    "function": {
        "name": "add_two_numbers",
        "description": "Add two numbers.",
        "parameters": {
            "type": "object",
            "required": ["a", "b"],
            "properties": {
                "a": {"type": "integer", "description": "The first number"},
                "b": {"type": "integer", "description": "The second number"}
            }
        }
    }
})
tools.append({
    "type": "function",
    "function": {
        "name": "remember",
        "description": "Permanently store information to remember for later.",
        "parameters": {
            "type": "object",
            "required": ["label", "content"],
            "properties": {
                "note_name": {
                    "type": "string",
                    "description": "A short phrase describing the information"
                },
                "content": {
                    "type": "string",
                    "description": "The information to be noted"
                }
            }
        }
    }
})
tools.append({
    "type": "function",
    "function": {
        "name": "get_notes",
        "description": "Retreive a list of permanantly stored information. For use with `remember` and `recall`.",
    }
})
tools.append({
    "type": "function",
    "function": {
        "name": "recall",
        "description": "Retreive information from a persistent source based on a description. To be used alongside `remember` and `recall`.",
        "parameters": {
            "type": "object",
            "required": ["note_names"],
            "properties": {
                "note_names": {
                    "type": "array",
                    "items": {
                        "type": "string"
                    },
                    "description": "A list of notes to retreive data from"
                }
            }
        }
    }
})
tools.append(
    {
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
)


TOOL_MAP = {
    "write_file": write_file,
    "add_two_numbers": add_two_numbers,
    "remember": remember,
    "get_notes": get_notes,
    "recall": recall
}

def dispatch_tool(name, args):
    fn = TOOL_MAP.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    return fn(**args)

def chat(user_input: str, thinking_mode: str="auto"):
    global history
    history.append({"role": "user", "content": user_input})
    
    while True:
        full_reply = ""
        thinking = ""
        tool_calls = None
        should_think = True if thinking_mode == "reasoning" else False
        if thinking_mode == "Auto" and classify_prompt.route_prompt(user_input) == "REASONING":
            should_think = True
        #print(f"* The model will {"reason" if should_think else "not reason"} for this response.")
        for chunk in ollama.chat(model="gemma4:26b", messages=history, think=should_think, stream=True, tools=tools):
            message = chunk["message"]
            if message.get("thinking"):
                token = chunk["message"]["thinking"]
                thinking += token
                #console.print(Text(token, style="italic dim"), end="")
            if message.get("content"):
                token = chunk["message"]["content"]
                full_reply += token
                #console.print(Text(token), end="")
            if message.get("tool_calls"):
                tool_calls = message["tool_calls"]
        #console.clear()
        #console.print(Markdown(full_reply))

        history.append({"role": "assistant", "content": full_reply, "tool_calls": tool_calls})

        if not tool_calls:
            return
        
        for tool_call in tool_calls:
            name = tool_call["function"]["name"]
            args = tool_call["function"]["arguments"]
            #print(f"Tool call: {name}({args})")
            #confirm = choice(
                #message="Allow?",
                #options=[("Yes", "Yes"), ("No", "No")],
                #default="No"
            #)
            #if confirm == "Yes":
                #result = dispatch_tool(name, args)
            #else:
                #result = "User denied this action"
            result = dispatch_tool(name, args)
            history.append({"role": "tool", "content": result})
        

def add_file_to_context(file_path):
    # TODO: Check permissions here
    with open(file_path) as f:
        content = f.read()
    history.append({
        "role": "user",
        "content" : f"Here is the file `{file_path}`:\n```\n{content}\n```"
    })

def save_history():
    # TODO: Verification
    # TODO: Use XML tags
    with open(CHAT_HISTORY_PATH, 'w') as f:
        for chat in history:
            if chat["content"] != "":
                f.write(f"~~~chat-msg-{chat["role"]}\n{chat["content"]}\n~~~\n")

def read_history():
    global history
    # TODO: Verification
    with open(CHAT_HISTORY_PATH, 'r') as f:
        content = f.read()

    # Regex pattern:
    # Group 1: The role (everything after 'chat-msg:' up to the newline)
    # Group 2: The message content (everything between the backticks)
    pattern = r"~~~chat-msg-(.*?)\n(.*?)\n~~~\n"
    matches = re.findall(pattern, content, re.DOTALL)

    history = []
    for role, message_content in matches:
        history.append({
            'role': role.strip(),
            'content': message_content.strip()
        })



command_completer = FuzzyCompleter(NestedCompleter.from_nested_dict({
    "/q": None,
    "/thinking": {
        "auto",
        "reasoning",
        "direct"
    }
}))

# kb = KeyBindings()
# @kb.add('enter')
# def _(event):
#     event.app.exit()

# @kb.add('escape-enter')
# def _(event):
#     event.current_buffer.insert_text('\n')

# prompt_style = Style.
session = PromptSession()

if __name__ == "__main__":
    read_history()
    thinking_mode = "Auto"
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
            print(history)
            save_history()
            quit()
        elif i.lower()[0:9] == "/thinking":
            arg = i.lower()[10:]
            if arg not in ("auto", "reasoning", "direct"):
                print("Invalid thinking mode.")
                continue
            else:
                thinking_mode = arg
                print(f"Thinking mode set to: {arg}")
                continue
        print("\nThinking...")
        chat(i, thinking_mode=thinking_mode)