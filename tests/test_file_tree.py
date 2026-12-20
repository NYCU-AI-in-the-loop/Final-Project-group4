from impactmap import file_tree


def test_files_are_grouped_under_the_deepest_folder_they_share():
    files = [".github/workflows/notify-on-merge.yml", "evals/results/run1.json", ".github/PULL_REQUEST_TEMPLATE.md",
             "app.py", "evals/results/run1.md"]
    assert file_tree.groups(files) == [
        (".github/", [(".github/workflows/notify-on-merge.yml", "workflows/notify-on-merge.yml"),
                      (".github/PULL_REQUEST_TEMPLATE.md", "PULL_REQUEST_TEMPLATE.md")]),
        ("evals/results/", [("evals/results/run1.json", "run1.json"), ("evals/results/run1.md", "run1.md")]),
        ("", [("app.py", "app.py")]),
    ]


def test_suggestions_come_from_the_ai_then_importers_then_neighbours_and_skip_listed_files():
    all_files = ["shop/cart.py", "shop/checkout.py", "shop/models.py", "web/views.py", "README.md"]
    got = file_tree.suggestions(["shop/cart.py"], worth_checking=["shop/models.py"],
                                importers=["web/views.py", "shop/cart.py"], all_files=all_files)
    assert got == ["shop/models.py", "web/views.py", "shop/checkout.py"]
    assert len(file_tree.suggestions(["a/x"], [], [], [f"a/{i}" for i in range(20)])) == file_tree.MAX_SUGGESTIONS


def test_a_typed_path_is_cleaned_like_git_lists_it():
    assert file_tree.clean("  ./shop\\cart.py ") == "shop/cart.py"
    assert file_tree.clean("/shop/cart.py") == "shop/cart.py"
