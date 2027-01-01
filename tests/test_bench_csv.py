from app.bench_csv import MAX_ROWS, parse_import_csv

GOOD = '''task_title,prompt,response,author_type,author_label
Explain DNS,Explain how DNS works,"DNS maps names to IPs.
It caches answers.",llm,model-a
Explain DNS,,Phonebook for the internet,human,cohort-a
Sum,Add two numbers,"print(1+2)",,
'''


def test_valid_file_is_parsed_with_defaults_and_shared_prompts():
    rows, errors = parse_import_csv(GOOD)
    assert errors == [] and len(rows) == 3
    assert rows[0]["content"] == "DNS maps names to IPs.\nIt caches answers."  # quoted newlines survive
    assert rows[1]["prompt"] == "Explain how DNS works"  # a later row reuses the task's prompt
    assert (rows[2]["author_type"], rows[2]["task_type"], rows[2]["author_label"]) == ("llm", "text", "")
    assert (rows[1]["author_type"], rows[1]["author_label"]) == ("human", "cohort-a")


def test_missing_required_columns_are_reported_with_help():
    rows, errors = parse_import_csv("title,answer\nA,B\n")
    assert rows == [] and "task_title" in errors[0] and "response" in errors[0] and "Columns:" in errors[0]


def test_bad_values_are_reported_with_row_numbers():
    text = "task_title,prompt,response,author_type,task_type\nT,P,ok,robot,text\n,P,x,llm,text\nT,P,,llm,poem\n"
    rows, errors = parse_import_csv(text)
    joined = "\n".join(errors)
    assert "Row 2: author_type must be human or llm" in joined
    assert "Row 3: task_title must be 1-200 characters" in joined
    assert "Row 4: response must be" in joined and "Row 4: task_type must be text or code" in joined
    assert rows == []


def test_a_task_without_any_prompt_is_an_error():
    rows, errors = parse_import_csv("task_title,response\nNo prompt task,hello\n")
    assert errors == ["Task 'No prompt task' needs a prompt on at least one of its rows"]


def test_blank_lines_bom_and_empty_files():
    rows, errors = parse_import_csv("\ufefftask_title,prompt,response\n\nT,P,hello\n,,\n")
    assert errors == [] and [r["content"] for r in rows] == ["hello"]
    assert parse_import_csv("task_title,prompt,response\n")[1] == ["The file has no data rows"]
    assert parse_import_csv("")[1] and parse_import_csv("")[0] == []


def test_row_limit():
    body = "task_title,prompt,response\n" + "".join(f"T,P,answer {i}\n" for i in range(MAX_ROWS + 5))
    rows, errors = parse_import_csv(body)
    assert len(rows) == MAX_ROWS and any("More than" in e for e in errors)


def test_extra_columns_are_ignored():
    rows, errors = parse_import_csv("task_title,prompt,response,notes\nT,P,hello,ignore me\n")
    assert errors == [] and rows[0]["content"] == "hello"
