from setuptools import setup, find_packages
setup(
    name='codebeat',
    version='0.3',
    description='CodeBeat is a line-by-line Python function tracer for debugging and performance analysis. It measures execution time per line across multiple runs, showing mean and standard deviation to identify bottlenecks',
    author='Suman Kumar Raj',
    author_email='sumanraj112002@gmail.com',
    url='https://github.com/SKR18156592/CodeBeat',
    license='MIT',
    packages=find_packages(exclude=['tests']),
    python_requires=">=3.10",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",


)
