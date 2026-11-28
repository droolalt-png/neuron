# Neuron

Neuron is an experiment in whether a system can learn from research papers and use what it learned on a later task. The prototype runs. Achieving that goal is still an open problem.

This first public snapshot contains one small part of the prototype. Given a source text, `sentence_evidence.py` assigns IDs to passages so a citation can point back to the exact words in that version of the source. Whether those words support a claim is a separate question.

Run the example checks with Python 3.10 or newer:

```sh
python -m unittest -v
```

The two checks use invented text. One retrieves a cited passage. The other changes the source and checks that the old citation is rejected.
