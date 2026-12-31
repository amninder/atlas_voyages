# Python Requrement Libs

The python libraries lies in the directory called "requires" inside which there is
base.txt which includes all the libraries, prod.txt which inherits from base.txt
along with the libraries that we will use at the time of deployment to our infrastructure,
a dev.txt file that inherits from prod.txt (and therefore base.txt) along with all the
requirements for development to write code, test etc.
