"""Demo content used by seed.py: one complete subject (Python Programming) with
5 units, 5 COs, 7 POs, a CO-PO matrix and 40 questions with answer keys.

Question tuple format:
 (unit_no, topic, type, marks, difficulty, bloom, text, options, correct_option, model_answer, marking_points)
"""

UNITS = [
    (1, "Introduction to Python", ["Features of Python", "Data types and variables", "Operators and expressions",
                                   "Input and output functions"]),
    (2, "Control Flow and Functions", ["Conditional statements", "Looping statements", "Functions and arguments",
                                       "Recursion and lambda"]),
    (3, "Data Structures", ["Lists", "Tuples", "Dictionaries", "Sets", "Strings"]),
    (4, "Object Oriented Programming", ["Classes and objects", "Constructors", "Inheritance",
                                        "Polymorphism and encapsulation"]),
    (5, "Files, Exceptions and Modules", ["File handling", "Exception handling", "Modules and packages"]),
]

COS = [
    ("CO1", "Explain the basic features, data types and operators of Python."),
    ("CO2", "Apply control structures and functions to solve simple problems."),
    ("CO3", "Use lists, tuples, dictionaries, sets and strings to organise data."),
    ("CO4", "Develop programs using object-oriented concepts."),
    ("CO5", "Handle files and exceptions and use modules in Python programs."),
]

# Diploma-level Programme Outcomes (NBA format)
POS = [
    ("PO1", "Basic and discipline-specific knowledge: apply knowledge of basic mathematics, science and "
            "engineering fundamentals to solve engineering problems."),
    ("PO2", "Problem analysis: identify and analyse well-defined engineering problems using codified standard methods."),
    ("PO3", "Design/development of solutions: design solutions for well-defined technical problems and assist "
            "with the design of systems components or processes."),
    ("PO4", "Engineering tools, experimentation and testing: apply modern engineering tools and appropriate "
            "techniques to conduct standard tests and measurements."),
    ("PO5", "Engineering practices for society, sustainability and environment: apply appropriate technology "
            "in the context of society, sustainability, environment and ethical practices."),
    ("PO6", "Project management: use engineering management principles individually, as a team member or a "
            "leader to manage projects and effectively communicate about well-defined engineering activities."),
    ("PO7", "Life-long learning: ability to analyse individual needs and engage in updating in the context of "
            "technological changes."),
]

MATRIX = {
    "CO1": {"PO1": 3, "PO2": 1, "PO4": 1, "PO7": 1},
    "CO2": {"PO1": 2, "PO2": 3, "PO3": 2, "PO4": 2, "PO7": 1},
    "CO3": {"PO1": 2, "PO2": 2, "PO3": 3, "PO4": 2},
    "CO4": {"PO1": 2, "PO2": 2, "PO3": 3, "PO4": 2, "PO6": 1, "PO7": 2},
    "CO5": {"PO1": 2, "PO2": 1, "PO3": 2, "PO4": 3, "PO5": 1, "PO7": 2},
}

Q = [
    # ---------------- Unit 1
    (1, "Features of Python", "mcq", 1, "Easy", "Remember",
     "Which of the following is the correct way to write a single-line comment in Python?",
     ["// comment", "# comment", "/* comment */", "<!-- comment -->"], 1, None, None),
    (1, "Data types and variables", "mcq", 1, "Easy", "Understand",
     "What is the output of print(type(3.0))?",
     ["<class 'int'>", "<class 'float'>", "<class 'str'>", "<class 'complex'>"], 1, None, None),
    (1, "Operators and expressions", "mcq", 1, "Medium", "Apply",
     "What is the result of the expression 7 // 2 in Python?", ["3.5", "3", "4", "1"], 1, None, None),
    (1, "Features of Python", "short", 2, "Easy", "Remember", "List any four features of Python.", None, None,
     "Python is simple and easy to learn, interpreted, dynamically typed, object-oriented, portable "
     "(platform independent), has a large standard library and is free and open source.",
     [("Any two correct features", 1), ("Two more correct features", 1)]),
    (1, "Input and output functions", "short", 2, "Medium", "Understand",
     "Differentiate between the input() and print() functions.", None, None,
     "input() reads a line typed by the user from the keyboard and returns it as a string; an optional prompt "
     "can be shown. print() displays values on the screen, separated by sep and ending with end (newline by default).",
     [("Correct purpose of input(): reads user input as a string", 1),
      ("Correct purpose of print(): displays output on screen", 1)]),
    (1, "Operators and expressions", "short", 2, "Medium", "Understand",
     "What are identity operators in Python? Give an example.", None, None,
     "Identity operators 'is' and 'is not' check whether two variables refer to the same object in memory. "
     "Example: a = [1]; b = a; a is b gives True.",
     [("Definition of is / is not", 1), ("Correct example", 1)]),
    (1, "Data types and variables", "long", 10, "Medium", "Understand",
     "Explain the different data types available in Python with suitable examples.", None, None,
     "Numeric types: int (10), float (3.14), complex (2+3j). Boolean: bool (True/False). Sequence types: str "
     "('hello'), list ([1, 2]), tuple ((1, 2)), range. Mapping: dict ({'a': 1}). Set types: set ({1, 2}), "
     "frozenset. NoneType (None). Python is dynamically typed and type() returns the type of a value.",
     [("Numeric types (int, float, complex) with examples", 3), ("Sequence types (str, list, tuple) with examples", 3),
      ("Mapping and set types with examples", 2), ("Boolean/None types and dynamic typing explained", 2)]),
    (1, "Operators and expressions", "long", 10, "Hard", "Apply",
     "Explain arithmetic, relational and logical operators in Python with a program that demonstrates each.",
     None, None,
     "Arithmetic: + - * / // % ** . Relational: == != > < >= <= return True or False. Logical: and, or, not "
     "combine conditions. Program: a, b = 10, 3; print(a + b, a // b, a % b, a ** b); print(a > b, a == b); "
     "print(a > 5 and b > 5, not a > b).",
     [("Arithmetic operators listed and explained", 3), ("Relational operators listed and explained", 2),
      ("Logical operators listed and explained", 2), ("Correct demonstration program with output", 3)]),
    # ---------------- Unit 2
    (2, "Looping statements", "mcq", 1, "Easy", "Remember",
     "Which keyword is used to skip the rest of the current loop iteration?",
     ["break", "continue", "pass", "skip"], 1, None, None),
    (2, "Looping statements", "mcq", 1, "Medium", "Apply",
     "How many times does the loop `for i in range(2, 10, 3):` execute?", ["2", "3", "4", "8"], 1, None, None),
    (2, "Recursion and lambda", "mcq", 1, "Medium", "Understand",
     "Which of the following correctly defines a lambda function that returns the square of x?",
     ["lambda x: x*x", "lambda(x): return x*x", "def lambda x: x*x", "lambda x -> x*x"], 0, None, None),
    (2, "Conditional statements", "short", 2, "Easy", "Remember",
     "Write the syntax of the if-elif-else statement.", None, None,
     "if condition1:\n    statements\nelif condition2:\n    statements\nelse:\n    statements",
     [("Correct if / elif / else keywords with conditions", 1), ("Correct colons and indentation", 1)]),
    (2, "Looping statements", "short", 2, "Medium", "Understand",
     "What is the difference between break and continue?", None, None,
     "break terminates the loop immediately and control goes to the statement after the loop. continue skips "
     "the remaining statements of the current iteration and moves to the next iteration.",
     [("break explained", 1), ("continue explained", 1)]),
    (2, "Functions and arguments", "short", 2, "Medium", "Understand",
     "What are default arguments? Give an example.", None, None,
     "A default argument has a value assigned in the function definition and is used when the caller does not "
     "pass it. Example: def greet(name='Student'): print('Hello', name); greet() prints Hello Student.",
     [("Definition of default argument", 1), ("Correct example", 1)]),
    (2, "Functions and arguments", "long", 10, "Medium", "Understand",
     "Explain the different types of function arguments in Python with examples.", None, None,
     "Positional (required) arguments are matched by position. Keyword arguments are passed as name=value. "
     "Default arguments have default values in the definition. Variable-length arguments: *args collects extra "
     "positional values into a tuple and **kwargs collects extra keyword values into a dictionary.",
     [("Positional arguments with example", 2), ("Keyword arguments with example", 2),
      ("Default arguments with example", 2), ("*args and **kwargs with examples", 4)]),
    (2, "Recursion and lambda", "long", 10, "Hard", "Apply",
     "Write a Python program to find the factorial of a number using recursion and explain how recursion works.",
     None, None,
     "def fact(n):\n    if n <= 1:\n        return 1\n    return n * fact(n - 1)\nn = int(input('Enter n: '))\n"
     "print(fact(n))\nRecursion means a function calls itself. It needs a base case to stop. Each call waits on "
     "the call stack and the results are returned back up the stack.",
     [("Correct recursive function with base case", 4), ("Input, function call and output", 2),
      ("Explanation of recursion and base case", 2), ("Trace or example output", 2)]),
    # ---------------- Unit 3
    (3, "Tuples", "mcq", 1, "Easy", "Remember", "Which of the following data types is immutable?",
     ["list", "dictionary", "set", "tuple"], 3, None, None),
    (3, "Strings", "mcq", 1, "Medium", "Apply", "What is the output of 'Python'[1:4]?",
     ["Pyt", "yth", "ytho", "tho"], 1, None, None),
    (3, "Dictionaries", "mcq", 1, "Easy", "Remember",
     "Which dictionary method updates a dictionary with the key-value pairs of another dictionary?",
     ["append()", "add()", "update()", "insert()"], 2, None, None),
    (3, "Lists", "short", 2, "Easy", "Understand", "Differentiate between a list and a tuple.", None, None,
     "A list is mutable, written with square brackets [ ] and has methods like append and remove. A tuple is "
     "immutable, written with parentheses ( ), is faster and can be used as a dictionary key.",
     [("Mutability difference", 1), ("Syntax or usage difference", 1)]),
    (3, "Sets", "short", 2, "Easy", "Remember", "What is a set? Mention any two set operations.", None, None,
     "A set is an unordered collection of unique elements written with { }. Operations: union (|), "
     "intersection (&), difference (-), symmetric difference (^).",
     [("Definition of set", 1), ("Any two set operations", 1)]),
    (3, "Strings", "short", 2, "Medium", "Remember", "Write any four string methods with their use.", None, None,
     "upper() converts to uppercase; lower() converts to lowercase; strip() removes surrounding spaces; "
     "replace(a, b) replaces text; split() splits into a list; find() returns the index of a substring.",
     [("Two string methods with use", 1), ("Two more string methods with use", 1)]),
    (3, "Lists", "long", 10, "Medium", "Understand",
     "Explain list operations and any five list methods with examples.", None, None,
     "Operations: indexing, slicing, concatenation (+), repetition (*), membership (in) and len(). Methods: "
     "append(x), insert(i, x), remove(x), pop(i), sort(), reverse(), extend(), count(), index() with examples.",
     [("List creation, indexing and slicing", 2), ("Operations +, *, in and len()", 2),
      ("Five list methods with examples", 5), ("Correct syntax in examples", 1)]),
    (3, "Dictionaries", "long", 10, "Hard", "Apply",
     "Write a Python program to count the frequency of each word in a sentence using a dictionary, and explain "
     "the dictionary methods used.", None, None,
     "s = input('Sentence: ')\nfreq = {}\nfor w in s.split():\n    freq[w] = freq.get(w, 0) + 1\nfor k, v in "
     "freq.items():\n    print(k, v)\nsplit() breaks the sentence into words; get(key, default) returns the "
     "current count or 0; items() returns the key-value pairs.",
     [("Reading the sentence and splitting into words", 2), ("Correct counting logic using a dictionary", 4),
      ("Printing the result", 2), ("Explanation of get(), items() and split()", 2)]),
    # ---------------- Unit 4
    (4, "Constructors", "mcq", 1, "Easy", "Remember", "Which method is called automatically when an object is created?",
     ["__del__()", "__init__()", "__str__()", "__new_object__()"], 1, None, None),
    (4, "Classes and objects", "mcq", 1, "Easy", "Understand", "What does the self parameter in a method refer to?",
     ["The class itself", "The current object (instance)", "The parent class", "A global variable"], 1, None, None),
    (4, "Inheritance", "mcq", 1, "Medium", "Remember",
     "Which type of inheritance has one child class derived from two or more parent classes?",
     ["Single", "Multilevel", "Multiple", "Hierarchical"], 2, None, None),
    (4, "Classes and objects", "short", 2, "Easy", "Remember", "Define class and object.", None, None,
     "A class is a user-defined blueprint that groups data (attributes) and functions (methods). An object is an "
     "instance of a class with its own values for the attributes.",
     [("Definition of class", 1), ("Definition of object", 1)]),
    (4, "Polymorphism and encapsulation", "short", 2, "Medium", "Understand",
     "What is method overriding? Give an example.", None, None,
     "When a child class defines a method with the same name as a method in its parent class, the child's version "
     "replaces (overrides) the parent's. Example: class Animal: def sound(self): print('...'); "
     "class Dog(Animal): def sound(self): print('Bark').",
     [("Definition of method overriding", 1), ("Correct example", 1)]),
    (4, "Polymorphism and encapsulation", "short", 2, "Medium", "Understand",
     "How is encapsulation achieved in Python?", None, None,
     "By bundling data and methods in a class and restricting direct access using a single underscore "
     "(_protected) or double underscore (__private, name mangling), with access through getter/setter methods.",
     [("Bundling data and methods / data hiding", 1), ("Use of _ and __ or getters and setters", 1)]),
    (4, "Inheritance", "long", 10, "Medium", "Understand",
     "Explain the different types of inheritance in Python with suitable programs.", None, None,
     "Single (B inherits A), multiple (C inherits A and B), multilevel (C inherits B which inherits A), "
     "hierarchical (B and C inherit A) and hybrid (a combination). super() calls the parent class method.",
     [("Single inheritance with program", 2), ("Multiple inheritance with program", 2),
      ("Multilevel inheritance with program", 2), ("Hierarchical or hybrid inheritance with program", 2),
      ("Use of super() explained", 2)]),
    (4, "Constructors", "long", 10, "Hard", "Create",
     "Design a class BankAccount with deposit, withdraw and display methods, and write a program that uses it. "
     "Explain the role of the constructor.", None, None,
     "class BankAccount:\n    def __init__(self, name, balance=0):\n        self.name = name\n        "
     "self.balance = balance\n    def deposit(self, amt):\n        self.balance += amt\n    def withdraw(self, amt):"
     "\n        if amt > self.balance:\n            print('Insufficient balance')\n        else:\n            "
     "self.balance -= amt\n    def display(self):\n        print(self.name, self.balance)\nThe constructor "
     "__init__ runs automatically when an object is created and initialises its attributes.",
     [("Class with constructor initialising attributes", 3), ("deposit and withdraw methods with balance check", 3),
      ("display method and creating/using an object", 2), ("Explanation of the constructor", 2)]),
    # ---------------- Unit 5
    (5, "File handling", "mcq", 1, "Easy", "Remember", "Which file mode opens a file for appending at the end?",
     ["'r'", "'w'", "'a'", "'x'"], 2, None, None),
    (5, "Exception handling", "mcq", 1, "Easy", "Remember",
     "Which block is always executed whether an exception occurs or not?",
     ["try", "except", "else", "finally"], 3, None, None),
    (5, "Modules and packages", "mcq", 1, "Medium", "Apply",
     "Which statement imports only the sqrt function from the math module?",
     ["import math.sqrt", "from math import sqrt", "import sqrt from math", "using math.sqrt"], 1, None, None),
    (5, "File handling", "short", 2, "Medium", "Understand",
     "What is the use of the with statement in file handling?", None, None,
     "The with statement opens a file and closes it automatically when the block ends, even if an error occurs. "
     "Example: with open('a.txt') as f: data = f.read()",
     [("Automatically closes the file (resource management)", 1), ("Correct example", 1)]),
    (5, "Exception handling", "short", 2, "Easy", "Remember",
     "Define exception. Name any two built-in exceptions.", None, None,
     "An exception is an error that occurs during program execution and disrupts the normal flow. Examples: "
     "ZeroDivisionError, ValueError, TypeError, IndexError, FileNotFoundError.",
     [("Definition of exception", 1), ("Any two built-in exceptions", 1)]),
    (5, "Modules and packages", "short", 2, "Easy", "Remember", "What is a package in Python?", None, None,
     "A package is a folder of related Python modules (usually with an __init__.py file), imported using dot "
     "notation, for example import mypackage.module.",
     [("Definition of package", 1), ("Structure or import example", 1)]),
    (5, "File handling", "long", 10, "Medium", "Apply",
     "Explain file handling in Python. Write a program to copy the contents of one file to another.", None, None,
     "open(filename, mode) with modes r, w, a, r+ and b. Methods: read(), readline(), readlines(), write(), "
     "writelines(), close(). The with statement closes files automatically. Program: with open('src.txt') as s, "
     "open('dst.txt', 'w') as d: d.write(s.read())",
     [("Opening files and file modes", 3), ("Read and write methods", 3), ("Correct copy program", 3),
      ("Closing files / with statement", 1)]),
    (5, "Exception handling", "long", 10, "Hard", "Apply",
     "Explain exception handling using try, except, else and finally with a program that handles division by "
     "zero and invalid input.", None, None,
     "try contains code that may fail; except catches specific exceptions; else runs when no exception occurs; "
     "finally always runs. Program: try: a = int(input()); b = int(input()); c = a / b except ZeroDivisionError: "
     "print('Cannot divide by zero') except ValueError: print('Enter numbers only') else: print(c) finally: "
     "print('Done').",
     [("Purpose of try and except", 2), ("else and finally explained", 2),
      ("Program handling ZeroDivisionError and ValueError", 4), ("Correct output explanation", 2)]),
]

STUDENTS = [
    ("Arun Kumar R", "25508801"), ("Divya S", "25508802"), ("Mohammed Irfan", "25508803"),
    ("Priya Dharshini K", "25508804"), ("Karthik V", "25508805"), ("Nandhini M", "25508806"),
    ("Sanjay P", "25508807"), ("Keerthana R", "25508808"), ("Vignesh B", "25508809"), ("Harini T", "25508810"),
]
# rough ability of each student (fraction of marks they usually score) -> realistic analytics
ABILITY = [0.85, 0.78, 0.62, 0.9, 0.55, 0.7, 0.35, 0.8, 0.45, 0.68]
