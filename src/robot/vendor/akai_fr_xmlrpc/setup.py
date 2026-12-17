#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import setuptools
from setuptools import find_packages

setuptools.setup(
    name='akai-fr-xmlrpc',
    version='1.0.0',
    description='法奥机器人 XML-RPC SDK 重构版',
    author='Shunkai Xing',
    author_email='xingshunkai@qq.com',
    long_description='',
    long_description_content_type='text/markdown',
    url='https://github.com/akai/akai-fr-xmlrpc',
    packages=find_packages(exclude=['example']),
    classifiers="""
        Development Status :: 4 - Beta
        Programming Language :: Python :: 3 :: Only
        Programming Language :: Python :: 3.8
        Programming Language :: Python :: 3.9
        Programming Language :: Python :: 3.10
        Programming Language :: Python :: 3.11
        Programming Language :: Python :: 3.12
        License :: OSI Approved :: MIT License
        Operating System :: OS Independent
        Intended Audience :: Developers
        Intended Audience :: Science/Research
        Topic :: Scientific/Engineering :: Artificial Intelligence
        Topic :: Software Development :: Embedded Systems
    """.splitlines(),
    python_requires='>=3.8',
    install_requires=[],
)
