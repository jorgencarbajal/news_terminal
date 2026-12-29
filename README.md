# (12/29/26 - Data pipeline complete-ish)

# News Terminal

In our busy lives it is hard to follow the news and be in the know about what is going on. Balancing work, school, kids, and everything in between makes it difficult to keep track of what is happening. In the financial world, news moves quickly. "Buy the rumor, sell the news" is an adage that simply means to accumulate a position while the news is developing, and by the time the rest of the world finds out, you sell. By the time you get around to doomscrolling through your X feed, or attempting to sift through the paywalled news sources, you'd likely be buying the news.

This terminal is designed to keep you in the know about the things that matter. The homepage will display a watchlist of stories, handpicked through the discovery process, that will help paint a picture of how things are developing. I believe the discovery tab will likely be the heart of the project (in constant development). This tab will allow you to customize your watchlist to your liking, given what you find important.

## Structure (12/29/26)

### scripts/

Inside this folder are the scripts for all the data pipelines that have been built. Our `deploy/` dir has all the `.service` and `.timer` files that fire at certain times of day in order to collect current data. There is a lot of lag in the data, and a future improvement would be to make this as close to real time as we can. These scripts essentially call the fetch and parse functions and orchestrate all the work. All the types of data can be found in `src/news_terminal/store/schema.sql`.

### deploy/

As mentioned above, this is a directory of all the `.service` and `.timer` files that get fired at certain times of day.

### src/news_terminal/sources/

This is where the heart of all the pipelines lives. Each source has its own file that gets called by its corresponding script. All the fetching/parsing/organizing happens here.

### src/news_terminal/store/

A file that connects to the database, one that saves the raw HTML/JSON/RSS content, and the schema that shows the types of data we are collecting.

### src/news_terminal/internals.py

A file that helps produce market internals from the price data.

### src/news_terminal/record.py

Defines the structure of all our news articles and posts.

### test/

Testing

### web/

Everything regarding the page being hosted.