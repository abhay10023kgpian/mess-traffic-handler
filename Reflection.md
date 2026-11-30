What I got Wrong : I got wrong at part when understanding complexity around traffic distribution during first half and second half. Then after talking to Om Da and researched online and found a research paper on distribuition that how public with No class distributes during a window.

What I would Cut : I added postgresDb and text to sql layer for modularity and scalable perspective, but since csv size is small and data format is simple, so it can directly be used without a postgresdb and text to sql layer.

Where AI helped : Research around forcasting and defining code struture and debugging, defining forecast equations with the data I fetched, then I analyzed data points and fine tuned them.

Where AI wasted time : it generated forcasting data outside window with wrong values and also the text to sql layer generated wrong queries with ai written prompts, it made me realise AI needs proper inspection - manually observed and told the right distribution windows, pattern and refined system prompts myself that gave accurate answers.
